package nl.nvict.pass.data

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import app.keemobile.kotpass.constants.BasicField
import app.keemobile.kotpass.cryptography.EncryptedValue
import app.keemobile.kotpass.database.Credentials
import app.keemobile.kotpass.database.KeePassDatabase
import app.keemobile.kotpass.database.decode
import app.keemobile.kotpass.database.encode
import app.keemobile.kotpass.database.header.KdfParameters
import app.keemobile.kotpass.database.modifiers.binaries
import app.keemobile.kotpass.database.modifiers.modifyContent
import app.keemobile.kotpass.database.modifiers.modifyCredentials
import app.keemobile.kotpass.database.modifiers.modifyEntry
import app.keemobile.kotpass.database.modifiers.modifyGroup
import app.keemobile.kotpass.database.modifiers.moveEntry
import app.keemobile.kotpass.database.modifiers.moveGroup
import app.keemobile.kotpass.database.modifiers.removeEntry
import app.keemobile.kotpass.database.modifiers.withHistory
import app.keemobile.kotpass.errors.CryptoError
import app.keemobile.kotpass.errors.FormatError
import app.keemobile.kotpass.models.DeletedObject
import app.keemobile.kotpass.models.Entry
import app.keemobile.kotpass.models.EntryFields
import app.keemobile.kotpass.models.EntryValue
import app.keemobile.kotpass.models.Group
import app.keemobile.kotpass.models.Meta
import app.keemobile.kotpass.models.TimeData
import okio.ByteString.Companion.toByteString
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest
import java.security.SecureRandom
import java.text.SimpleDateFormat
import java.time.Instant
import java.util.Date
import java.util.Locale
import java.util.UUID

class WrongKeyException : Exception()
class NotADatabaseException : Exception()
class KeyChangedElsewhereException : Exception()
class StorageException(message: String, cause: Throwable? = null) : Exception(message, cause)

/** Een extra veld zoals KeePass dat kent (alles behalve titel, gebruikersnaam, wachtwoord, URL en notities). */
data class CustomField(val name: String, val value: String, val protected: Boolean)

/** Een bijlage van een item (de inhoud haal je op met [Vault.attachment]). */
data class AttachmentInfo(val name: String, val size: Int, val hash: String)

data class EntryItem(
    val uuid: UUID,
    val title: String,
    val username: String,
    val password: String,
    val url: String,
    val notes: String = "",
    val fields: List<CustomField> = emptyList(),
    val attachments: List<AttachmentInfo> = emptyList(),
    val groupUuid: UUID? = null,
    /** Pad van de groep zonder de hoofdgroep, bv. "Werk / Klanten"; leeg = hoofdgroep. */
    val groupPath: String = "",
)

data class GroupItem(
    val uuid: UUID,
    val name: String,
    val parent: UUID?,
    /** Volledig pad zonder de hoofdgroep; leeg voor de hoofdgroep zelf. */
    val path: String,
    val depth: Int,
    val entryCount: Int,
    val groupCount: Int,
)

/** Wachtwoord en (optioneel) sleutelbestand: alles wat nodig is om te ontgrendelen. */
class Secret(val password: String, val keyfile: ByteArray?) {
    fun credentials(): Credentials = when {
        keyfile != null && password.isEmpty() -> Credentials.from(keyfile)
        keyfile != null -> Credentials.from(EncryptedValue.fromString(password), keyfile)
        else -> Credentials.from(EncryptedValue.fromString(password))
    }
}

/**
 * De geopende database. Elke wijziging wordt meteen opgeslagen. Vóór het opslaan wordt
 * gekeken of het bestand intussen door een ander apparaat is gewijzigd; dan worden de
 * twee versies eerst samengevoegd.
 */
class Vault private constructor(
    private val context: Context,
    val uri: Uri,
    private var db: KeePassDatabase,
    private var fingerprint: String,
) {
    /** De sleutel waarmee het bestand op schijf versleuteld is (wijkt even af tijdens een wachtwoordwijziging). */
    private var diskCredentials: Credentials = db.credentials

    /** Grootte van bijlagen per hash (uitpakken kost tijd; de inhoud bij een hash verandert nooit). */
    private val sizes = HashMap<String, Int>()

    val name: String
        get() = db.content.meta.name.ifBlank { displayName(context, uri).removeSuffix(".kdbx") }

    val rootUuid: UUID get() = db.content.group.uuid

    private val recycleBin: UUID?
        get() = db.content.meta.recycleBinUuid?.takeIf { bin -> bin != rootUuid && findGroup(bin) != null }

    // ------------------------------------------------------------- lezen

    /** Alle items, behalve die in de prullenbak. */
    fun entries(): List<EntryItem> {
        val out = mutableListOf<EntryItem>()
        walk { group, path, _ -> group.entries.forEach { out.add(it.toItem(group.uuid, path)) } }
        return out.sortedBy { it.title.lowercase(Locale.ROOT) }
    }

    /** Alle groepen in boomvolgorde (hoofdgroep eerst), zonder de prullenbak. */
    fun groups(): List<GroupItem> {
        val out = mutableListOf<GroupItem>()
        walk { group, path, depth ->
            out.add(GroupItem(group.uuid, group.name, parentOf(group.uuid), path, depth,
                group.entries.size, group.groups.count { it.uuid != recycleBin }))
        }
        return out
    }

    fun get(uuid: UUID): EntryItem? = entries().firstOrNull { it.uuid == uuid }

    private fun walk(block: (Group, String, Int) -> Unit) {
        val bin = recycleBin
        fun go(g: Group, path: String, depth: Int) {
            if (bin != null && g.uuid == bin) return
            block(g, path, depth)
            g.groups.sortedBy { it.name.lowercase(Locale.ROOT) }.forEach { child ->
                go(child, if (path.isEmpty()) child.name else "$path / ${child.name}", depth + 1)
            }
        }
        go(db.content.group, "", 0)
    }

    private fun findGroup(uuid: UUID): Group? {
        fun find(g: Group): Group? = if (g.uuid == uuid) g else g.groups.firstNotNullOfOrNull(::find)
        return find(db.content.group)
    }

    private fun parentOf(uuid: UUID): UUID? {
        fun find(g: Group): UUID? {
            if (g.groups.any { it.uuid == uuid }) return g.uuid
            return g.groups.firstNotNullOfOrNull(::find)
        }
        return find(db.content.group)
    }

    private fun findEntry(uuid: UUID): Entry? {
        fun find(g: Group): Entry? = g.entries.firstOrNull { it.uuid == uuid } ?: g.groups.firstNotNullOfOrNull(::find)
        return find(db.content.group)
    }

    /** Inhoud van een bijlage, of null als die niet (meer) bestaat. */
    fun attachment(entry: UUID, name: String): ByteArray? {
        val ref = findEntry(entry)?.binaries?.firstOrNull { it.name == name } ?: return null
        return db.binaries[ref.hash]?.getContent()
    }

    // ------------------------------------------------------------- items

    fun add(group: UUID?, title: String, username: String, password: String, url: String,
            notes: String = "", fields: List<CustomField> = emptyList()): UUID {
        val target = group?.takeIf { findGroup(it) != null } ?: rootUuid
        val entry = Entry(uuid = UUID.randomUUID(), fields = buildFields(title, username, password, url, notes, fields))
        db = db.modifyGroup(target) { copy(entries = entries + entry) }
        save()
        return entry.uuid
    }

    fun update(uuid: UUID, title: String, username: String, password: String, url: String,
               notes: String, fields: List<CustomField>, group: UUID?) {
        val current = get(uuid) ?: throw StorageException(T("Dit item bestaat niet meer.", "This item no longer exists."))
        val changed = current.title != title || current.username != username || current.password != password ||
            current.url != url || current.notes != notes || current.fields != fields
        val moved = group != null && group != current.groupUuid && findGroup(group) != null
        if (!changed && !moved) return
        if (changed) {
            val now = Instant.now()
            db = db.modifyEntry(uuid) {
                withHistory {
                    copy(
                        fields = buildFields(title, username, password, url, notes, fields),
                        times = (times ?: TimeData.create(now)).copy(lastModificationTime = now, lastAccessTime = now),
                    )
                }
            }
        }
        if (moved) db = db.moveEntry(uuid, group!!)
        save()
    }

    /** Naar de prullenbak als de database die gebruikt (zoals KeePass), anders echt verwijderen. */
    fun delete(uuid: UUID) {
        val bin = recycleBin
        db = if (bin != null && db.content.meta.recycleBinEnabled) db.moveEntry(uuid, bin) else db.removeEntry(uuid)
        save()
    }

    /** Koppelt een Android-app aan een item (veld AndroidApp, zoals KeePassDX), zodat invullen het voortaan herkent. */
    fun linkApp(uuid: UUID, packageName: String) {
        val entry = findEntry(uuid) ?: return
        val existing = entry.fields.entries.filter { it.key == APP_FIELD || it.key.startsWith("$APP_FIELD ") || it.key.startsWith("${APP_FIELD}_") }
        if (existing.any { it.value.content == packageName }) return
        val key = if (existing.isEmpty()) APP_FIELD else "${APP_FIELD}_${existing.size + 1}"
        db = db.modifyEntry(uuid) { copy(fields = fields + (key to EntryValue.Plain(packageName))) }
        save()
    }

    // ------------------------------------------------------------- groepen

    fun addGroup(parent: UUID?, name: String): UUID {
        val target = parent?.takeIf { findGroup(it) != null } ?: rootUuid
        val group = Group(uuid = UUID.randomUUID(), name = name)
        db = db.modifyGroup(target) { copy(groups = groups + group) }
        save()
        return group.uuid
    }

    fun renameGroup(uuid: UUID, name: String) {
        if (uuid == rootUuid) {
            db = db.modifyContent { copy(meta = meta.copy(name = name, nameChanged = Instant.now())) }
        }
        db = db.modifyGroup(uuid) { copy(name = name) }
        save()
    }

    fun moveGroup(uuid: UUID, parent: UUID) {
        if (uuid == rootUuid || uuid == parent) return
        // Niet in een eigen subgroep zetten
        var p: UUID? = parent
        while (p != null) {
            if (p == uuid) return
            p = parentOf(p)
        }
        db = db.moveGroup(uuid, parent)
        save()
    }

    /**
     * Groep weg: naar de prullenbak als de database die gebruikt, anders alleen als hij leeg is.
     * @return false als de groep niet leeg is en er geen prullenbak is.
     */
    fun deleteGroup(uuid: UUID): Boolean {
        if (uuid == rootUuid) return false
        val group = findGroup(uuid) ?: return true
        val bin = recycleBin
        if (bin != null && db.content.meta.recycleBinEnabled) {
            db = db.moveGroup(uuid, bin)
        } else {
            if (group.entries.isNotEmpty() || group.groups.isNotEmpty()) return false
            val parent = parentOf(uuid) ?: return false
            db = db.modifyGroup(parent) { copy(groups = groups.filter { it.uuid != uuid }) }
            db = db.modifyContent { copy(deletedObjects = deletedObjects + DeletedObject(uuid, Instant.now())) }
        }
        save()
        return true
    }

    // ------------------------------------------------------------- hoofdwachtwoord

    /** Nieuw hoofdwachtwoord (het sleutelbestand blijft gelijk). Haalt eerst wijzigingen van andere apparaten op. */
    fun changePassword(newSecret: Secret) {
        refresh()
        db = db.modifyCredentials { newSecret.credentials() }
        val current = try { Storage.read(context, uri) } catch (e: StorageException) { null }
        if (current != null) Backups.keep(context, uri, current)
        write()
    }

    /** Controleert of dit het huidige wachtwoord + sleutelbestand is. */
    fun matches(secret: Secret): Boolean = try {
        decode(encode(db), secret.credentials())
        true
    } catch (e: WrongKeyException) {
        false
    }

    // ------------------------------------------------------------- opslaan

    fun hasChangedOnDisk(): Boolean = sha256(Storage.read(context, uri)) != fingerprint

    /** Wijzigingen van een ander apparaat ophalen; null als er niets veranderd is. */
    fun refresh(): Merge.Result? {
        val current = Storage.read(context, uri)
        if (sha256(current) == fingerprint) return null
        val result = Merge.merge(db, decodeOther(current))
        db = result.database
        fingerprint = sha256(current)
        if (result.localHasMore) write()
        return result
    }

    /** @return true als er wijzigingen van een ander apparaat zijn samengevoegd. */
    fun save(): Boolean {
        val current = try { Storage.read(context, uri) } catch (e: StorageException) { null }
        var merged = false
        if (current != null && sha256(current) != fingerprint) {
            db = Merge.merge(db, decodeOther(current)).database
            merged = true
        }
        if (current != null) Backups.keep(context, uri, current)
        write()
        return merged
    }

    private fun write() {
        val data = encode(db)
        Storage.write(context, uri, data)
        fingerprint = sha256(data)
        diskCredentials = db.credentials
    }

    private fun decodeOther(bytes: ByteArray): KeePassDatabase = try {
        decode(bytes, diskCredentials)
    } catch (e: WrongKeyException) {
        throw KeyChangedElsewhereException()
    }

    private fun Entry.toItem(group: UUID, path: String): EntryItem {
        val custom = fields.entries
            .filter { it.key !in STANDARD }
            .map { CustomField(it.key, it.value.content, it.value is EntryValue.Encrypted) }
            .sortedBy { it.name.lowercase(Locale.ROOT) }
        val attachments = binaries.map { ref ->
            val hex = ref.hash.hex()
            val size = sizes.getOrPut(hex) {
                try { db.binaries[ref.hash]?.getContent()?.size ?: 0 } catch (_: Exception) { 0 }
            }
            AttachmentInfo(ref.name, size, hex)
        }
        return EntryItem(
            uuid = uuid,
            title = fields.title?.content ?: "",
            username = fields.userName?.content ?: "",
            password = fields.password?.content ?: "",
            url = fields.url?.content ?: "",
            notes = fields.notes?.content ?: "",
            fields = custom,
            attachments = attachments,
            groupUuid = group,
            groupPath = path,
        )
    }

    companion object {
        const val APP_FIELD = "AndroidApp"
        private const val ARGON2_MEMORY = 67_108_864UL // 64 MiB
        private const val ARGON2_ITERATIONS = 5UL
        private const val ARGON2_PARALLELISM = 2U
        private val STANDARD = setOf(
            BasicField.Title(), BasicField.UserName(), BasicField.Password(), BasicField.Url(), BasicField.Notes(),
        )

        fun open(context: Context, uri: Uri, secret: Secret): Vault {
            val bytes = Storage.read(context, uri)
            val db = decode(bytes, secret.credentials())
            return Vault(context.applicationContext, uri, db, sha256(bytes))
        }

        fun create(context: Context, uri: Uri, name: String, secret: Secret): Vault {
            val random = SecureRandom()
            val salt = ByteArray(32).also(random::nextBytes).toByteString()
            val blank = KeePassDatabase.Ver4x.create(
                rootName = name,
                meta = Meta(generator = "NVict Pass", name = name, recycleBinEnabled = false),
                credentials = secret.credentials(),
                random = random,
            )
            val db = blank.copy(
                header = blank.header.copy(
                    kdfParameters = KdfParameters.Argon2(
                        variant = KdfParameters.Argon2.Variant.Argon2id,
                        salt = salt,
                        parallelism = ARGON2_PARALLELISM,
                        memory = ARGON2_MEMORY,
                        iterations = ARGON2_ITERATIONS,
                        version = 0x13U,
                        secretKey = null,
                        associatedData = null,
                    )
                )
            )
            val data = encode(db)
            Storage.write(context, uri, data)
            return Vault(context.applicationContext, uri, decode(data, secret.credentials()), sha256(data))
        }

        private fun encode(db: KeePassDatabase): ByteArray =
            ByteArrayOutputStream().use { out -> db.encode(out); out.toByteArray() }

        private fun decode(bytes: ByteArray, credentials: Credentials): KeePassDatabase = try {
            KeePassDatabase.decode(ByteArrayInputStream(bytes), credentials)
        } catch (e: CryptoError.InvalidKey) {
            throw WrongKeyException()
        } catch (e: CryptoError.InvalidCipherText) {
            throw WrongKeyException()
        } catch (e: FormatError) {
            throw NotADatabaseException()
        }

        private fun buildFields(
            title: String, username: String, password: String, url: String, notes: String, custom: List<CustomField>,
        ): EntryFields {
            val pairs = mutableListOf(
                BasicField.Title() to EntryValue.Plain(title),
                BasicField.UserName() to EntryValue.Plain(username),
                BasicField.Password() to EntryValue.Encrypted(EncryptedValue.fromString(password)),
                BasicField.Url() to EntryValue.Plain(url),
                BasicField.Notes() to EntryValue.Plain(notes),
            )
            custom.filter { it.name.isNotBlank() && it.name !in STANDARD }.forEach { field ->
                pairs += field.name to (
                    if (field.protected) EntryValue.Encrypted(EncryptedValue.fromString(field.value))
                    else EntryValue.Plain(field.value)
                    )
            }
            return EntryFields.of(*pairs.toTypedArray())
        }

        fun sha256(bytes: ByteArray): String =
            MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

        fun displayName(context: Context, uri: Uri): String {
            try {
                context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                    if (c.moveToFirst()) {
                        val value = c.getString(0)
                        if (!value.isNullOrBlank()) return value
                    }
                }
            } catch (_: Exception) {
            }
            return uri.lastPathSegment?.substringAfterLast('/') ?: "database.kdbx"
        }
    }
}

/** Lezen en schrijven via de Android-opslag (werkt met elke cloud-app die bestanden aanbiedt). */
object Storage {
    fun read(context: Context, uri: Uri): ByteArray = try {
        context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
            ?: throw StorageException(T("Het bestand kan niet worden geopend.", "The file cannot be opened."))
    } catch (e: StorageException) {
        throw e
    } catch (e: SecurityException) {
        throw StorageException(T("Geen toegang meer tot het bestand. Kies het opnieuw.", "No access to the file anymore. Choose it again."), e)
    } catch (e: Exception) {
        throw StorageException(T("Het bestand kan niet worden gelezen", "The file cannot be read") + " (${e.message}).", e)
    }

    fun write(context: Context, uri: Uri, data: ByteArray) {
        var lastError: Exception? = null
        // "wt" = schrijven en inkorten. Niet elke cloud-app kent dat, daarom ook "rwt" en "w".
        for (mode in listOf("wt", "rwt", "w")) {
            try {
                val stream = context.contentResolver.openOutputStream(uri, mode) ?: continue
                stream.use { it.write(data); it.flush() }
                // Controle: staat precies dit bestand er nu? (vangt ook een niet-ingekort bestand af)
                if (read(context, uri).contentEquals(data)) return
                lastError = StorageException(T("Controle na het opslaan klopt niet.", "Check after saving failed."))
            } catch (e: Exception) {
                lastError = e
            }
        }
        throw StorageException(T("Opslaan is niet gelukt", "Saving failed") + " (${lastError?.message}).", lastError)
    }
}

/** De laatste 5 versies van elke database blijven in de app bewaard. */
object Backups {
    private const val KEEP = 5

    fun keep(context: Context, uri: Uri, data: ByteArray) {
        try {
            val dir = File(context.filesDir, "backups/" + Vault.sha256(uri.toString().toByteArray()).take(12))
            dir.mkdirs()
            val stamp = SimpleDateFormat("yyyy-MM-dd HHmmss", Locale.ROOT).format(Date())
            File(dir, "$stamp.kdbx").writeBytes(data)
            dir.listFiles()?.sortedByDescending { it.lastModified() }?.drop(KEEP)?.forEach { it.delete() }
        } catch (_: Exception) {
            // Een mislukte back-up mag opslaan niet tegenhouden
        }
    }
}
