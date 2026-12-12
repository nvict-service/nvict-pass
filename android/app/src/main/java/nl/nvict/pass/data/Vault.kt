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
import app.keemobile.kotpass.database.modifiers.modifyEntry
import app.keemobile.kotpass.database.modifiers.modifyParentGroup
import app.keemobile.kotpass.database.modifiers.removeEntry
import app.keemobile.kotpass.database.modifiers.withHistory
import app.keemobile.kotpass.errors.CryptoError
import app.keemobile.kotpass.errors.FormatError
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

data class EntryItem(
    val uuid: UUID,
    val title: String,
    val username: String,
    val password: String,
    val url: String,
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
    val name: String
        get() = db.content.meta.name.ifBlank { displayName(context, uri).removeSuffix(".kdbx") }

    fun entries(): List<EntryItem> {
        val recycleBin = db.content.meta.recycleBinUuid
        val out = mutableListOf<EntryItem>()
        fun walk(g: Group) {
            if (recycleBin != null && g.uuid == recycleBin) return
            g.entries.forEach { out.add(it.toItem()) }
            g.groups.forEach(::walk)
        }
        walk(db.content.group)
        return out.sortedBy { it.title.lowercase(Locale.ROOT) }
    }

    fun get(uuid: UUID): EntryItem? = entries().firstOrNull { it.uuid == uuid }

    fun add(title: String, username: String, password: String, url: String): UUID {
        val entry = Entry(uuid = UUID.randomUUID(), fields = buildFields(title, username, password, url, ""))
        db = db.modifyParentGroup { copy(entries = entries + entry) }
        save()
        return entry.uuid
    }

    fun update(uuid: UUID, title: String, username: String, password: String, url: String) {
        val current = get(uuid) ?: throw StorageException("Dit item bestaat niet meer.")
        if (current.title == title && current.username == username && current.password == password && current.url == url) return
        val now = Instant.now()
        db = db.modifyEntry(uuid) {
            withHistory {
                val notes = fields.notes?.content ?: ""
                copy(
                    fields = fields + buildFields(title, username, password, url, notes),
                    times = (times ?: TimeData.create(now)).copy(lastModificationTime = now, lastAccessTime = now),
                )
            }
        }
        save()
    }

    fun delete(uuid: UUID) {
        db = db.removeEntry(uuid)
        save()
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
    }

    private fun decodeOther(bytes: ByteArray): KeePassDatabase = try {
        decode(bytes, db.credentials)
    } catch (e: WrongKeyException) {
        throw KeyChangedElsewhereException()
    }

    companion object {
        private const val ARGON2_MEMORY = 64UL * 1024UL * 1024UL
        private const val ARGON2_ITERATIONS = 5UL
        private const val ARGON2_PARALLELISM = 2U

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

        private fun buildFields(title: String, username: String, password: String, url: String, notes: String) =
            EntryFields.of(
                BasicField.Title() to EntryValue.Plain(title),
                BasicField.UserName() to EntryValue.Plain(username),
                BasicField.Password() to EntryValue.Encrypted(EncryptedValue.fromString(password)),
                BasicField.Url() to EntryValue.Plain(url),
                BasicField.Notes() to EntryValue.Plain(notes),
            )

        private fun Entry.toItem() = EntryItem(
            uuid = uuid,
            title = fields.title?.content ?: "",
            username = fields.userName?.content ?: "",
            password = fields.password?.content ?: "",
            url = fields.url?.content ?: "",
        )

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
            ?: throw StorageException("Het bestand kan niet worden geopend.")
    } catch (e: StorageException) {
        throw e
    } catch (e: SecurityException) {
        throw StorageException("Geen toegang meer tot het bestand. Kies het opnieuw.", e)
    } catch (e: Exception) {
        throw StorageException("Het bestand kan niet worden gelezen (${e.message}).", e)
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
                lastError = StorageException("Controle na het opslaan klopt niet.")
            } catch (e: Exception) {
                lastError = e
            }
        }
        throw StorageException("Opslaan is niet gelukt (${lastError?.message}).", lastError)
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
