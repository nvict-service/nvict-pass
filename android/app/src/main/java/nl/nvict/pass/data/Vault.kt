package nl.nvict.pass.data

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import app.keemobile.kotpass.constants.BasicField
import app.keemobile.kotpass.constants.GroupOverride
import app.keemobile.kotpass.constants.PredefinedIcon
import app.keemobile.kotpass.cryptography.EncryptedValue
import app.keemobile.kotpass.database.Credentials
import app.keemobile.kotpass.database.KeePassDatabase
import app.keemobile.kotpass.database.decode
import app.keemobile.kotpass.database.encode
import app.keemobile.kotpass.database.header.KdfParameters
import app.keemobile.kotpass.database.modifiers.binaries
import app.keemobile.kotpass.database.modifiers.modifyBinaries
import app.keemobile.kotpass.models.BinaryData
import app.keemobile.kotpass.models.BinaryReference
import app.keemobile.kotpass.database.modifiers.modifyContent
import app.keemobile.kotpass.database.modifiers.modifyCredentials
import app.keemobile.kotpass.database.modifiers.modifyEntry
import app.keemobile.kotpass.database.modifiers.modifyGroup
import app.keemobile.kotpass.database.modifiers.modifyMeta
import app.keemobile.kotpass.database.modifiers.moveEntry
import app.keemobile.kotpass.database.modifiers.moveGroup
import app.keemobile.kotpass.database.modifiers.removeEntry
import app.keemobile.kotpass.database.modifiers.withHistory
import app.keemobile.kotpass.errors.CryptoError
import app.keemobile.kotpass.errors.FormatError
import app.keemobile.kotpass.models.CustomDataValue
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
import nl.nvict.pass.ui.ICONS

/**
 * Item aanpassen zonder de tijden te overschrijven. (kotpass' `modifyEntry` zet na het blok altijd de oude tijden
 * terug met alleen een nieuwe wijzigtijd; daardoor ging een gewijzigde vervaldatum verloren.) Het blok moet zelf
 * `lastModificationTime` bijwerken. De volgorde van de items blijft gelijk.
 */
internal fun KeePassDatabase.editEntry(uuid: UUID, block: Entry.() -> Entry): KeePassDatabase {
    fun Group.edit(): Group =
        if (entries.any { it.uuid == uuid }) copy(entries = entries.map { if (it.uuid == uuid) it.block() else it })
        else copy(groups = groups.map { it.edit() })
    return modifyContent { copy(group = group.edit()) }
}

class WrongKeyException : Exception()
class NotADatabaseException : Exception()
class KeyChangedElsewhereException : Exception()
class StorageException(message: String, cause: Throwable? = null) : Exception(message, cause)

/** Een extra veld zoals KeePass dat kent (alles behalve titel, gebruikersnaam, wachtwoord, URL en notities). */
data class CustomField(val name: String, val value: String, val protected: Boolean)

/** Een bijlage van een item (de inhoud haal je op met [Vault.attachment]). */
data class AttachmentInfo(val name: String, val size: Int, val hash: String)

/** Bijlage bij bewaren in het venster Bewerken: [data] = null houdt de bestaande bijlage [name] van het item. */
class NewAttachment(val name: String, val data: ByteArray? = null)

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
    /** Pictogram: plaats in [nl.nvict.pass.ui.ICONS] (0-68 = de nummers van KeePass, daarna de extra pictogrammen). */
    val icon: Int = 0,
    /** Eigen pictogram uit de database (zie [Vault.customIcon]); voor dit item gaat het voor [icon]. */
    val customIcon: UUID? = null,
    val favorite: Boolean = false,
    val tags: List<String> = emptyList(),
    /** Verloopdatum; null = verloopt niet. */
    val expires: Instant? = null,
    val created: Instant? = null,
    val modified: Instant? = null,
    /** Wanneer het huidige wachtwoord is ingesteld (uit de geschiedenis). */
    val passwordChanged: Instant? = null,
    val historyCount: Int = 0,
    /** Passkey in dit item: de website (relying party) en gebruikersnaam; "" = geen passkey. */
    val passkeyRp: String = "",
    val passkeyUser: String = "",
)

/** Een eerdere versie van een item; [index] 0 = de meest recente eerdere versie. */
data class HistoryVersion(
    val index: Int,
    val modified: Instant?,
    val title: String,
    val username: String,
    val password: String,
    val url: String,
    val notes: String,
)

/** Nieuwe verloopdatum voor [Vault.update]; [at] null = verloopt niet. */
data class Expiry(val at: Instant?)

/** Iets in de prullenbak: een item of een hele groep. */
data class TrashItem(
    val uuid: UUID,
    val title: String,
    val subtitle: String,
    val isGroup: Boolean,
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
    val icon: Int = 48,
    val customIcon: UUID? = null,
    /** Eigen kleur van de groep (#rrggbb) of "". */
    val color: String = "",
)

/** Wachtwoord en (optioneel) sleutelbestand: alles wat nodig is om te ontgrendelen. */
class Secret(val password: String, val keyfile: ByteArray?) {
    fun credentials(): Credentials = when {
        keyfile != null && password.isEmpty() -> Credentials.from(keyfile)
        keyfile != null -> Credentials.from(EncryptedValue.fromString(password), keyfile)
        else -> Credentials.from(EncryptedValue.fromString(password))
    }
}

/** Wat samenvoegen met een ander bestand oplevert; er is dan nog niets gewijzigd (zie [Vault.previewMerge]). */
class MergePreview internal constructor(
    internal val other: KeePassDatabase,
    /** Titels van items die erbij komen, een nieuwere versie (of andere groep) krijgen of uit de lijst verdwijnen. */
    val added: List<String>,
    val changed: List<String>,
    val removed: List<String>,
    /** Nieuwe groepen (volledig pad). */
    val groups: List<String>,
    /** false = geen kopie van deze database maar een andere database. */
    val sameDatabase: Boolean,
) {
    val isEmpty get() = added.isEmpty() && changed.isEmpty() && removed.isEmpty() && groups.isEmpty()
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
                group.entries.size, group.groups.count { it.uuid != recycleBin },
                IconStore.resolve(group.icon.ordinal, group.customData[IconStore.ICON_KEY]?.value),
                group.customIconUuid?.takeIf { it in db.content.meta.customIcons },
                group.customData[GROUP_COLOR]?.value ?: ""))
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

    /** De afbeelding (PNG e.d.) van een eigen pictogram uit de database. */
    fun customIcon(uuid: UUID): ByteArray? = db.content.meta.customIcons[uuid]?.data

    fun add(group: UUID?, title: String, username: String, password: String, url: String,
            notes: String = "", fields: List<CustomField> = emptyList(), icon: Int = 0,
            tags: List<String> = emptyList(), expires: Instant? = null,
            attachments: List<NewAttachment> = emptyList()): UUID {
        val target = group?.takeIf { findGroup(it) != null } ?: rootUuid
        val now = Instant.now()
        val entry = Entry(uuid = UUID.randomUUID(), fields = buildFields(title, username, password, url, notes, fields),
            tags = cleanTags(tags), times = TimeData.create(now).copy(expiryTime = expires, expires = expires != null),
            binaries = attachmentRefs(emptyList(), attachments))
            .withIcon(icon)
        db = db.modifyGroup(target) { copy(entries = entries + entry) }
        save()
        return entry.uuid
    }

    /**
     * [icon] = nieuw pictogram (plaats in ICONS; vervangt ook een eigen pictogram), [tags] nieuwe labels,
     * [expiry] nieuwe verloopdatum; null = ongewijzigd.
     */
    fun update(uuid: UUID, title: String, username: String, password: String, url: String,
               notes: String, fields: List<CustomField>, group: UUID?, icon: Int? = null,
               tags: List<String>? = null, expiry: Expiry? = null, attachments: List<NewAttachment>? = null) {
        val current = get(uuid) ?: throw StorageException(T("Dit item bestaat niet meer.", "This item no longer exists."))
        val iconChanged = icon != null && icon in ICONS.indices && (icon != current.icon || current.customIcon != null)
        val newTags = tags?.let(::cleanTags) ?: current.tags
        val expiryChanged = expiry != null && expiry.at?.epochSecond?.div(60) != current.expires?.epochSecond?.div(60)
        val changed = current.title != title || current.username != username || current.password != password ||
            current.url != url || current.notes != notes || current.fields != fields || iconChanged ||
            newTags != current.tags || expiryChanged ||
            (attachments != null && (attachments.map { it.name } != current.attachments.map { it.name } || attachments.any { it.data != null }))
        val moved = group != null && group != current.groupUuid && findGroup(group) != null
        if (!changed && !moved) return
        if (changed) {
            val now = Instant.now()
            // Eerst de nieuwe bijlagen in de database zetten; editEntry hieronder werkt op die nieuwe database
            val newBinaries = attachments?.let { attachmentRefs(findEntry(uuid)?.binaries ?: emptyList(), it) }
            db = db.editEntry(uuid) {
                withHistory {
                    val base = (times ?: TimeData.create(now)).copy(lastModificationTime = now, lastAccessTime = now)
                    val updated = copy(
                        // een passkey (KPEX_PASSKEY_*) blijft bij bewerken gewoon staan
                        fields = buildFields(title, username, password, url, notes, fields,
                            this.fields.entries.filter { Passkeys.isPasskeyField(it.key) }.associate { it.key to it.value }),
                        tags = newTags,
                        times = if (expiryChanged) base.copy(expiryTime = expiry!!.at, expires = expiry.at != null) else base,
                        binaries = newBinaries ?: this.binaries,
                    )
                    if (iconChanged) updated.withIcon(icon!!) else updated
                }
            }
        }
        if (moved) db = db.moveEntry(uuid, group!!)
        if (attachments != null) pruneBinaries()
        save()
    }

    private fun attachmentRefs(existing: List<BinaryReference>, attachments: List<NewAttachment>): List<BinaryReference> {
        val (updated, refs) = withAttachments(db, existing, attachments)
        db = updated
        return refs
    }

    private fun pruneBinaries() {
        db = pruneBinaries(db)
    }

    /** Naar de prullenbak (zoals KeePass); staat het item al in de prullenbak, dan definitief weg. */
    fun delete(uuid: UUID) {
        val parent = entryParent(uuid) ?: return
        if (isInBin(parent)) {
            db = db.removeEntry(uuid)
        } else {
            val bin = ensureBin()
            db = db.modifyEntry(uuid) { copy(customData = customData + (PREVIOUS_PARENT to CustomDataValue(parent.toString(), Instant.now()))) }
            db = db.moveEntry(uuid, bin)
        }
        save()
    }

    // ------------------------------------------------------------- passkeys

    /** Alle passkeys in de kluis (zonder de prullenbak). */
    fun passkeys(): List<Passkeys.Stored> {
        val out = mutableListOf<Passkeys.Stored>()
        walk { group, _, _ ->
            group.entries.forEach { e ->
                Passkeys.fromFields(e.uuid, e.fields.title?.content ?: "", e.fields.entries.associate { it.key to it.value.content })
                    ?.let(out::add)
            }
        }
        return out
    }

    /** Android-apps die deze passkey zonder extra vraag mogen gebruiken ("pakket|vingerafdruk"). */
    fun passkeyApps(uuid: UUID): Set<String> =
        findEntry(uuid)?.customData?.get(Passkeys.APPS_KEY)?.value?.split('\n')?.filter { it.isNotBlank() }?.toSet() ?: emptySet()

    fun allowPasskeyApp(uuid: UUID, app: String) {
        val apps = passkeyApps(uuid)
        if (app in apps) return
        val now = Instant.now()
        db = db.editEntry(uuid) {
            copy(customData = customData + (Passkeys.APPS_KEY to CustomDataValue((apps + app).joinToString("\n"), now)),
                times = (times ?: TimeData.create(now)).copy(lastModificationTime = now))
        }
        save()
    }

    /** Nieuwe passkey opslaan: in een bestaand item ([entry]) of als nieuw item in de groep "Passkeys". */
    fun addPasskey(reg: Passkeys.Registration, url: String, entry: UUID?, app: String?): UUID {
        val now = Instant.now()
        val passkeyFields = reg.fields().map { (name, value) ->
            name to (if (name in Passkeys.PROTECTED) EntryValue.Encrypted(EncryptedValue.fromString(value)) else EntryValue.Plain(value))
        }
        val apps = app?.let { mapOf(Passkeys.APPS_KEY to CustomDataValue(it, now)) } ?: emptyMap()
        val existing = entry?.let { findEntry(it) }
        if (existing != null) {
            db = db.editEntry(existing.uuid) {
                withHistory {
                    val kept = fields.entries.filter { !Passkeys.isPasskeyField(it.key) }.map { it.key to it.value }
                    copy(
                        fields = EntryFields.of(*(kept + passkeyFields).toTypedArray()),
                        tags = if (tags.any { it.equals(Passkeys.TAG, true) }) tags else tags + Passkeys.TAG,
                        customData = customData + apps,
                        times = (times ?: TimeData.create(now)).copy(lastModificationTime = now),
                    )
                }
            }
            save()
            return existing.uuid
        }
        val folder = db.content.group.groups.firstOrNull { it.name == Passkeys.GROUP }
        val groupUuid = folder?.uuid ?: UUID.randomUUID()
        if (folder == null) {
            val group = Group(uuid = groupUuid, name = Passkeys.GROUP, icon = iconOf(13))
            db = db.modifyGroup(rootUuid) { copy(groups = groups + group) }
        }
        val base = buildFields(reg.rpName.ifBlank { reg.rpId }, reg.username, "", url, "", emptyList())
        val item = Entry(
            uuid = UUID.randomUUID(),
            fields = EntryFields.of(*(base.entries.map { it.key to it.value } + passkeyFields).toTypedArray()),
            tags = listOf(Passkeys.TAG),
            customData = apps,
            times = TimeData.create(now),
        )
        db = db.modifyGroup(groupUuid) { copy(entries = entries + item) }
        save()
        return item.uuid
    }

    /** De passkey uit een item halen (de rest blijft); de oude versie gaat naar de geschiedenis. */
    fun removePasskey(uuid: UUID) {
        val entry = findEntry(uuid) ?: return
        if (entry.fields.keys.none { Passkeys.isPasskeyField(it) }) return
        val now = Instant.now()
        db = db.editEntry(uuid) {
            withHistory {
                copy(
                    fields = EntryFields.of(*fields.entries.filter { !Passkeys.isPasskeyField(it.key) }.map { it.key to it.value }.toTypedArray()),
                    tags = tags.filterNot { it.equals(Passkeys.TAG, true) },
                    customData = customData - Passkeys.APPS_KEY,
                    times = (times ?: TimeData.create(now)).copy(lastModificationTime = now),
                )
            }
        }
        save()
    }

    /** Meteen een automatische back-up maken van het bestand zoals het nu is opgeslagen. */
    fun backupNow() {
        AutoBackup.afterSave(context, name, Storage.read(context, uri))
    }

    /** Vastzetten bovenaan de lijst; reist mee naar andere apparaten (zonder geschiedenis). */
    fun setFavorite(uuid: UUID, favorite: Boolean) {
        val entry = findEntry(uuid) ?: return
        if ((entry.customData[FAVORITE] != null) == favorite) return
        val now = Instant.now()
        db = db.editEntry(uuid) {
            copy(
                customData = if (favorite) customData + (FAVORITE to CustomDataValue("1", now)) else customData - FAVORITE,
                times = (times ?: TimeData.create(now)).copy(lastModificationTime = now),
            )
        }
        save()
    }

    /** Alle labels in de database (zonder de prullenbak), op naam. */
    fun tags(): List<String> {
        val found = LinkedHashMap<String, String>()
        entries().forEach { e -> e.tags.forEach { found.putIfAbsent(it.lowercase(Locale.ROOT), it) } }
        return found.values.sortedBy { it.lowercase(Locale.ROOT) }
    }

    /** Eerdere versies van een item, nieuwste eerst. */
    fun history(uuid: UUID): List<HistoryVersion> =
        sortedHistory(findEntry(uuid) ?: return emptyList()).mapIndexed { i, h ->
            HistoryVersion(i, h.times?.lastModificationTime, h.fields.title?.content ?: "", h.fields.userName?.content ?: "",
                h.fields.password?.content ?: "", h.fields.url?.content ?: "", h.fields.notes?.content ?: "")
        }

    /** Een eerdere versie terugzetten; de huidige versie gaat eerst naar de geschiedenis. */
    fun restoreVersion(uuid: UUID, index: Int) {
        val entry = findEntry(uuid) ?: throw StorageException(T("Dit item bestaat niet meer.", "This item no longer exists."))
        val old = sortedHistory(entry).getOrNull(index)
            ?: throw StorageException(T("Deze versie bestaat niet meer.", "This version no longer exists."))
        val now = Instant.now()
        db = db.editEntry(uuid) {
            withHistory {
                val iconName = old.customData[IconStore.ICON_KEY]
                copy(
                    fields = old.fields,
                    binaries = old.binaries,
                    tags = old.tags,
                    icon = old.icon,
                    customIconUuid = old.customIconUuid,
                    customData = if (iconName != null) customData + (IconStore.ICON_KEY to iconName) else customData - IconStore.ICON_KEY,
                    times = (times ?: TimeData.create(now)).copy(lastModificationTime = now, lastAccessTime = now),
                )
            }
        }
        save()
    }

    fun setGroupColor(uuid: UUID, color: String) {
        val now = Instant.now()
        db = db.modifyGroup(uuid) {
            copy(
                customData = if (color.isEmpty()) customData - GROUP_COLOR else customData + (GROUP_COLOR to CustomDataValue(color, now)),
                times = (times ?: TimeData.create(now)).copy(lastModificationTime = now),
            )
        }
        save()
    }

    // ------------------------------------------------------------- importeren en exporteren

    /**
     * Records in een nieuwe groep zetten (met de mappen uit het bestand). Geeft (toegevoegd, overgeslagen): een item
     * dat precies zo al bestaat (titel, gebruikersnaam, wachtwoord, website) wordt overgeslagen.
     */
    fun importRecords(records: List<Transfer.Record>, groupName: String): Pair<Int, Int> {
        val existing = entries().map { listOf(it.title, it.username, it.password, it.url) }.toMutableSet()
        val now = Instant.now()
        // Opbouwen als boom en in één keer toevoegen
        class Node(val group: Group) {
            val children = LinkedHashMap<String, Node>()
            val entries = mutableListOf<Entry>()
            fun build(): Group = group.copy(groups = children.values.map { it.build() }, entries = entries)
        }
        val top = Node(Group(uuid = UUID.randomUUID(), name = groupName))
        var added = 0
        var skipped = 0
        for (r in records) {
            val key = listOf(r.title, r.username, r.password, r.url)
            if (key in existing) { skipped++; continue }
            var node = top
            r.group.replace('\\', '/').split('/').map { it.trim() }.filter { it.isNotEmpty() }.forEach { part ->
                node = node.children.getOrPut(part) { Node(Group(uuid = UUID.randomUUID(), name = part)) }
            }
            node.entries += Entry(
                uuid = UUID.randomUUID(),
                fields = buildFields(r.title, r.username, r.password, r.url, r.notes, emptyList()),
                tags = cleanTags(r.tags),
                customData = if (r.favorite) mapOf(FAVORITE to CustomDataValue("1", now)) else mapOf(),
            )
            existing += key
            added++
        }
        if (added > 0) {
            val built = top.build()
            db = db.modifyGroup(rootUuid) { copy(groups = groups + built) }
            save()
        }
        return added to skipped
    }

    /** Alle items (zonder de prullenbak) als CSV met de kolommen van KeePassXC. Niet versleuteld! */
    fun exportCsv(): String {
        val rootName = db.content.group.name.ifBlank { "Root" }
        val rows = mutableListOf<List<String>>()
        walk { group, path, _ ->
            val groupPath = if (path.isEmpty()) rootName else "$rootName/${path.replace(" / ", "/")}"
            group.entries.forEach { e ->
                rows += listOf(
                    groupPath, e.fields.title?.content ?: "", e.fields.userName?.content ?: "",
                    e.fields.password?.content ?: "", e.fields.url?.content ?: "", e.fields.notes?.content ?: "",
                    e.fields["otp"]?.content ?: "", e.icon.ordinal.toString(),
                    e.times?.lastModificationTime?.let(::isoTime) ?: "", e.times?.creationTime?.let(::isoTime) ?: "",
                )
            }
        }
        return Transfer.exportCsv(rows)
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

    /** Groep met alles erin naar de prullenbak; staat hij al in de prullenbak, dan definitief weg. */
    fun deleteGroup(uuid: UUID): Boolean {
        if (uuid == rootUuid || uuid == recycleBin) return false
        val parent = parentOf(uuid) ?: return false
        if (isInBin(parent)) {
            purgeGroup(uuid)
        } else {
            val bin = ensureBin()
            db = db.modifyGroup(uuid) { copy(customData = customData + (PREVIOUS_PARENT to CustomDataValue(parent.toString(), Instant.now()))) }
            db = db.moveGroup(uuid, bin)
        }
        save()
        return true
    }

    // ------------------------------------------------------------- prullenbak

    /** Wat er direct in de prullenbak staat (groepen eerst). */
    fun trash(): List<TrashItem> {
        val bin = recycleBin?.let(::findGroup) ?: return emptyList()
        val groups = bin.groups.sortedBy { it.name.lowercase(Locale.ROOT) }.map { g ->
            var count = 0
            fun countIn(x: Group) { count += x.entries.size; x.groups.forEach(::countIn) }
            countIn(g)
            TrashItem(g.uuid, g.name, if (count == 1) T("groep met 1 item", "group with 1 item") else T("groep met $count items", "group with $count items"), true)
        }
        val entries = bin.entries.sortedBy { (it.fields.title?.content ?: "").lowercase(Locale.ROOT) }.map { e ->
            TrashItem(e.uuid, e.fields.title?.content ?: "", e.fields.userName?.content ?: "", false)
        }
        return groups + entries
    }

    /** Terugzetten naar de groep waar het vandaan kwam (of de hoofdgroep als die er niet meer is). */
    fun restore(uuid: UUID) {
        val bin = recycleBin ?: return
        val entry = findEntry(uuid)
        val group = if (entry == null) findGroup(uuid) else null
        val previous = entry?.let { it.previousParentGroup ?: it.customData[PREVIOUS_PARENT]?.value?.let(::parseUuid) }
            ?: group?.let { it.previousParentGroup ?: it.customData[PREVIOUS_PARENT]?.value?.let(::parseUuid) }
        val target = previous?.takeIf { findGroup(it) != null && !isInBin(it) && it != bin } ?: rootUuid
        if (entry != null) {
            db = db.modifyEntry(uuid) { copy(customData = customData - PREVIOUS_PARENT) }
            db = db.moveEntry(uuid, target)
        } else if (group != null) {
            db = db.modifyGroup(uuid) { copy(customData = customData - PREVIOUS_PARENT) }
            db = db.moveGroup(uuid, target)
        } else {
            return
        }
        save()
    }

    /** Eén ding uit de prullenbak definitief verwijderen. */
    fun purge(uuid: UUID) {
        if (findEntry(uuid) != null) db = db.removeEntry(uuid) else if (findGroup(uuid) != null) purgeGroup(uuid) else return
        save()
    }

    /** Alles in de prullenbak definitief verwijderen. */
    fun emptyTrash() {
        val bin = recycleBin?.let(::findGroup) ?: return
        bin.entries.forEach { db = db.removeEntry(it.uuid) }
        bin.groups.forEach { purgeGroup(it.uuid) }
        save()
    }

    private fun purgeGroup(uuid: UUID) {
        val group = findGroup(uuid) ?: return
        val parent = parentOf(uuid) ?: return
        val now = Instant.now()
        val gone = mutableListOf<DeletedObject>()
        fun collect(g: Group) {
            gone += DeletedObject(g.uuid, now)
            g.entries.forEach { gone += DeletedObject(it.uuid, now) }
            g.groups.forEach(::collect)
        }
        collect(group)
        db = db.modifyGroup(parent) { copy(groups = groups.filter { it.uuid != uuid }) }
        db = db.modifyContent { copy(deletedObjects = deletedObjects + gone) }
    }

    /** Prullenbak zoals KeePass die maakt: een groep in de hoofdgroep, in de metagegevens aangewezen. */
    private fun ensureBin(): UUID {
        recycleBin?.let { bin ->
            if (!db.content.meta.recycleBinEnabled) db = db.modifyMeta { copy(recycleBinEnabled = true) }
            return bin
        }
        val bin = Group(
            uuid = UUID.randomUUID(), name = T("Prullenbak", "Recycle Bin"), icon = PredefinedIcon.TrashBin,
            enableAutoType = GroupOverride.Disabled, enableSearching = GroupOverride.Disabled,
        )
        db = db.modifyGroup(rootUuid) { copy(groups = groups + bin) }
        db = db.modifyMeta { copy(recycleBinEnabled = true, recycleBinUuid = bin.uuid, recycleBinChanged = Instant.now()) }
        return bin.uuid
    }

    private fun isInBin(group: UUID): Boolean {
        val bin = db.content.meta.recycleBinUuid ?: return false
        var cursor: UUID? = group
        while (cursor != null) {
            if (cursor == bin) return true
            cursor = parentOf(cursor)
        }
        return false
    }

    private fun entryParent(uuid: UUID): UUID? {
        fun find(g: Group): UUID? = if (g.entries.any { it.uuid == uuid }) g.uuid else g.groups.firstNotNullOfOrNull(::find)
        return find(db.content.group)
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

    // ------------------------------------------------------------- samenvoegen met een ander bestand

    /** De database zoals hij nu is: wat hier open staat plus wat een ander apparaat intussen in het bestand heeft gezet. */
    private fun upToDate(current: ByteArray): KeePassDatabase =
        if (sha256(current) == fingerprint) db else Merge.merge(db, decodeOther(current)).database

    /**
     * Bekijken wat samenvoegen met [source] oplevert, zonder iets te wijzigen. Zonder [secret] wordt de sleutel van deze
     * database geprobeerd; past die niet, dan [WrongKeyException].
     */
    fun previewMerge(source: Uri, secret: Secret? = null): MergePreview {
        val other = decode(Storage.read(context, source), secret?.credentials() ?: diskCredentials)
        val base = upToDate(Storage.read(context, uri))
        val old = Vault(context, uri, base, "")
        val new = Vault(context, uri, Merge.merge(base, other).database, "")
        val before = old.entries().associateBy { it.uuid }
        val after = new.entries().associateBy { it.uuid }
        val groupsBefore = old.groups().map { it.uuid }.toSet()
        return MergePreview(
            other = other,
            added = after.values.filter { it.uuid !in before }.map { it.title },
            changed = after.values.filter { item ->
                before[item.uuid]?.let { it.modified != item.modified || it.groupUuid != item.groupUuid } == true
            }.map { it.title },
            removed = before.values.filter { it.uuid !in after }.map { it.title },
            groups = new.groups().filter { it.uuid !in groupsBefore }.map { it.path },
            sameDatabase = Merge.related(base, other),
        )
    }

    /** Het bekeken bestand echt samenvoegen en opslaan; het andere bestand blijft ongemoeid. */
    fun merge(preview: MergePreview) {
        val current = Storage.read(context, uri)
        val previous = db
        db = Merge.merge(upToDate(current), preview.other).database
        Backups.keep(context, uri, current)
        try {
            write()
        } catch (e: Exception) {
            db = previous
            throw e
        }
    }

    private fun write() {
        val data = encode(db)
        Storage.write(context, uri, data)
        fingerprint = sha256(data)
        diskCredentials = db.credentials
        // Automatische back-up naar de gekozen map; een mislukte back-up mag opslaan niet tegenhouden
        AutoBackup.afterSave(context, name, data)
    }

    private fun decodeOther(bytes: ByteArray): KeePassDatabase = try {
        decode(bytes, diskCredentials)
    } catch (e: WrongKeyException) {
        throw KeyChangedElsewhereException()
    }

    private fun Entry.toItem(group: UUID, path: String): EntryItem {
        val custom = fields.entries
            .filter { it.key !in STANDARD && !Passkeys.isPasskeyField(it.key) }
            .map { CustomField(it.key, it.value.content, it.value is EntryValue.Encrypted) }
            .sortedBy { it.name.lowercase(Locale.ROOT) }
        val passkey = Passkeys.fromFields(uuid, fields.title?.content ?: "", fields.entries.associate { it.key to it.value.content })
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
            icon = IconStore.resolve(icon.ordinal, customData[IconStore.ICON_KEY]?.value),
            customIcon = customIconUuid?.takeIf { it in db.content.meta.customIcons },
            favorite = customData[FAVORITE] != null,
            tags = cleanTags(tags),
            expires = times?.takeIf { it.expires }?.expiryTime,
            created = times?.creationTime,
            modified = times?.lastModificationTime,
            passwordChanged = passwordChanged(this),
            historyCount = history.size,
            passkeyRp = passkey?.rpId ?: "",
            passkeyUser = passkey?.username ?: "",
        )
    }

    private fun sortedHistory(entry: Entry): List<Entry> =
        entry.history.sortedByDescending { it.times?.lastModificationTime ?: Instant.EPOCH }

    /** Wanneer het huidige wachtwoord is ingesteld: de oudste versie op rij met hetzelfde wachtwoord. */
    private fun passwordChanged(entry: Entry): Instant? {
        val current = entry.fields.password?.content ?: ""
        var changed = entry.times?.lastModificationTime
        for (version in sortedHistory(entry)) {
            if ((version.fields.password?.content ?: "") != current) return changed
            changed = version.times?.lastModificationTime ?: changed
        }
        return entry.times?.creationTime ?: changed
    }

    /** Pictogram opslaan: KeePass-nummer als icon, een extra pictogram ook als naam in CustomData. */
    private fun Entry.withIcon(index: Int): Entry {
        val (iconId, name) = IconStore.storage(index)
        return copy(
            icon = iconOf(iconId),
            customIconUuid = null,
            customData = if (name != null) customData + (IconStore.ICON_KEY to CustomDataValue(name, Instant.now()))
            else customData - IconStore.ICON_KEY,
        )
    }

    companion object {
        /** Verwijzingen voor de nieuwe lijst bijlagen; nieuwe inhoud komt bij de bijlagen van de database. */
        internal fun withAttachments(db: KeePassDatabase, existing: List<BinaryReference>,
                                     attachments: List<NewAttachment>): Pair<KeePassDatabase, List<BinaryReference>> {
            var result = db
            val refs = attachments.mapNotNull { a ->
                val data = a.data
                if (data == null) {
                    existing.firstOrNull { it.name == a.name }
                } else {
                    val binary = BinaryData.Uncompressed(false, data)
                    result = result.modifyBinaries { it + (binary.hash to binary) }
                    BinaryReference(binary.hash, a.name)
                }
            }
            return result to refs
        }

        /** Bijlagen die geen item (ook niet in de geschiedenis) meer gebruikt, gaan uit het bestand. */
        internal fun pruneBinaries(db: KeePassDatabase): KeePassDatabase {
            val used = HashSet<okio.ByteString>()
            fun visit(group: Group) {
                group.entries.forEach { e ->
                    e.binaries.forEach { used += it.hash }
                    e.history.forEach { h -> h.binaries.forEach { used += it.hash } }
                }
                group.groups.forEach(::visit)
            }
            visit(db.content.group)
            return if (db.binaries.keys.any { it !in used }) db.modifyBinaries { all -> all.filterKeys { it in used } } else db
        }

        const val APP_FIELD = "AndroidApp"
        const val FAVORITE = "NVictPass.Favorite"
        const val GROUP_COLOR = "NVictPass.Color"

        fun cleanTags(tags: List<String>): List<String> {
            val seen = LinkedHashMap<String, String>()
            tags.forEach { raw ->
                val tag = raw.replace(';', ' ').replace(',', ' ').trim()
                if (tag.isNotEmpty()) seen.putIfAbsent(tag.lowercase(Locale.ROOT), tag)
            }
            return seen.values.toList()
        }

        private fun isoTime(t: Instant): String = t.toString().substringBefore('.').removeSuffix("Z") + "Z"
        /** Waar iets in de prullenbak vandaan kwam (naast PreviousParentGroup, dat alleen KDBX 4.1 bewaart). */
        const val PREVIOUS_PARENT = "NVictPass.PreviousParent"
        private fun iconOf(index: Int): PredefinedIcon =
            PredefinedIcon.entries.getOrElse(index) { PredefinedIcon.Key }
        private fun parseUuid(text: String): UUID? = try { UUID.fromString(text) } catch (_: Exception) { null }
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
            keep: Map<String, EntryValue> = emptyMap(),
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
            keep.forEach { (name, value) -> pairs += name to value }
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
