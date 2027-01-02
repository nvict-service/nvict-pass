package nl.nvict.pass.ui

import android.app.Application
import android.content.Intent
import android.net.Uri
import android.webkit.MimeTypeMap
import androidx.core.content.FileProvider
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import nl.nvict.pass.data.CustomField
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Expiry
import nl.nvict.pass.data.HistoryVersion
import nl.nvict.pass.data.Transfer
import nl.nvict.pass.data.GroupItem
import nl.nvict.pass.data.KeyChangedElsewhereException
import nl.nvict.pass.data.MergePreview
import nl.nvict.pass.data.Keyfile
import nl.nvict.pass.data.NotADatabaseException
import nl.nvict.pass.data.Prefs
import nl.nvict.pass.data.RecentDatabase
import nl.nvict.pass.data.Secret
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.Storage
import nl.nvict.pass.data.StorageException
import nl.nvict.pass.data.T
import nl.nvict.pass.data.TrashItem
import nl.nvict.pass.data.NewAttachment
import nl.nvict.pass.data.Vault
import nl.nvict.pass.data.WrongKeyException
import nl.nvict.pass.security.BiometricVault
import java.io.File
import java.util.UUID
import javax.crypto.Cipher

sealed class Screen {
    data object Start : Screen()
    data class Unlock(val uri: String) : Screen()
    data object Create : Screen()
    data object Entries : Screen()
    data class Detail(val uuid: UUID) : Screen()
    data class Edit(val uuid: UUID?) : Screen()
    data object Settings : Screen()
    data object ChangePassword : Screen()
    data object Trash : Screen()
    data object Health : Screen()
    data class History(val uuid: UUID) : Screen()
}

/** Een database als tabblad bovenaan; [unlocked] = nu open. */
data class DbTab(val uri: String, val name: String, val unlocked: Boolean)

/** Samenvoegen met een ander bestand: eerst zo nodig het wachtwoord van dat bestand ([askKey]), dan het overzicht ([preview]). */
data class MergeState(
    val source: Uri,
    val name: String,
    val askKey: Boolean = false,
    val keyfile: Uri? = null,
    val keyfileName: String = "",
    val error: String = "",
    val preview: MergePreview? = null,
)

data class UiState(
    val screen: Screen = Screen.Start,
    /** Databases als tabbladen; [vaultUri] is het tabblad vooraan. */
    val tabs: List<DbTab> = emptyList(),
    val recent: List<RecentDatabase> = emptyList(),
    val vaultName: String = "",
    val vaultUri: String = "",
    val entries: List<EntryItem> = emptyList(),
    val groups: List<GroupItem> = emptyList(),
    val trash: List<TrashItem> = emptyList(),
    /** Groep die nu open is in de lijst; null = hoofdgroep. */
    val currentGroup: UUID? = null,
    val busy: Boolean = false,
    val busyText: String = "",
    val error: String = "",
    val message: String = "",
    val unlockKeyfile: String = "",
    val unlockKeyfileName: String = "",
    val biometricStatus: BiometricVault.Status = BiometricVault.Status.NONE,
    val biometricAvailable: Boolean = false,
    val useBiometric: Boolean = false,
    /** Na een wachtwoordwijziging: aanbieden om een nieuw noodblad af te drukken. */
    val passwordChanged: Boolean = false,
    /** Laatst gebruikt per item (alleen op dit toestel), voor sorteren. */
    val usedAt: Map<String, Long> = emptyMap(),
    /** Eerdere versies van het item in [Screen.History]. */
    val history: List<HistoryVersion> = emptyList(),
    /** Bezig met samenvoegen met een ander bestand; null = nee. */
    val merge: MergeState? = null,
)

/** Grootste bijlage die je kunt toevoegen (gelijk aan Windows). */
const val MAX_ATTACHMENT = 20 * 1024 * 1024

class MainViewModel(app: Application) : AndroidViewModel(app) {
    private val context get() = getApplication<Application>()
    val prefs = Prefs(app)
    private val _state = MutableStateFlow(UiState(recent = prefs.recent(), usedAt = prefs.usedAt()))
    val state: StateFlow<UiState> = _state

    /** De database van het tabblad vooraan (null als dat tabblad vergrendeld is). */
    private val vault: Vault? get() = _state.value.vaultUri.takeIf { it.isNotEmpty() }?.let { Session.get(it) }
    private var seenVersion = -1

    /** Open map per tabblad, zodat je na het wisselen terugkomt waar je was. */
    private val groupByTab = HashMap<String, UUID?>()

    /** Wordt door de activiteit gezet om biometrie te tonen (heeft een FragmentActivity nodig). */
    var biometricPrompt: ((cipher: Cipher, title: String, onSuccess: (Cipher) -> Unit) -> Unit)? = null

    init {
        // Tabbladen van de vorige keer, plus wat de invuldienst intussen heeft geopend
        val tabs = (prefs.openTabs + Session.vaults.map { it.uri.toString() }).distinct().ifEmpty {
            listOfNotNull(prefs.recent().firstOrNull()?.uri)
        }
        val active = prefs.activeTab.takeIf { it in tabs } ?: tabs.firstOrNull()
        update { copy(vaultUri = active ?: "") }
        setTabs(tabs)
        if (active != null) selectTab(active) else showStart()
        viewModelScope.launch {
            Session.version.collect { version ->
                if (version == seenVersion) return@collect
                seenVersion = version
                syncWithSession()
            }
        }
    }

    private fun update(block: UiState.() -> UiState) {
        _state.update { it.block() }
    }

    fun clearMessage() = update { copy(message = "") }

    // ------------------------------------------------------------- tabbladen

    private fun setTabs(uris: List<String>) {
        val list = uris.distinct()
        prefs.openTabs = list
        update { copy(tabs = list.map { tabFor(it) }) }
    }

    private fun tabFor(uri: String): DbTab {
        val open = Session.get(uri)
        val name = open?.name?.ifBlank { null } ?: prefs.find(uri)?.name?.ifBlank { null }
            ?: Vault.displayName(context, Uri.parse(uri)).removeSuffix(".kdbx")
        return DbTab(uri, name, open != null)
    }

    private fun refreshTabs() = update { copy(tabs = tabs.map { tabFor(it.uri) }) }

    /** Ander tabblad vooraan: de lijst van die database, of het ontgrendelscherm als hij op slot zit. */
    fun selectTab(uri: String) {
        val old = _state.value.vaultUri
        if (old.isNotEmpty() && old != uri) groupByTab[old] = _state.value.currentGroup
        prefs.activeTab = uri
        Session.setActive(uri)
        update { copy(vaultUri = uri, currentGroup = groupByTab[uri], merge = null) }
        val open = Session.get(uri)
        if (open != null) showOpened(open) else showUnlock(uri)
    }

    /** Tabblad sluiten: die database gaat op slot en verdwijnt uit de rij. */
    fun closeTab(uri: String) {
        val tabs = _state.value.tabs.map { it.uri }
        val index = tabs.indexOf(uri)
        if (Session.get(uri) != null) {
            seenVersion = Session.version.value + 1
            Session.close(context, uri)
        }
        groupByTab.remove(uri)
        val rest = tabs.filter { it != uri }
        setTabs(rest)
        if (_state.value.vaultUri == uri) {
            val next = rest.getOrNull(index.coerceAtMost(rest.lastIndex).coerceAtLeast(0))
            if (next != null) selectTab(next) else {
                update { copy(vaultUri = "", vaultName = "", entries = emptyList(), groups = emptyList(), currentGroup = null) }
                Session.setActive(null)
                showStart()
            }
        }
    }

    /** Iets anders (vergrendeltimer, invuldienst) heeft een database geopend, gewijzigd of gesloten. */
    private fun syncWithSession() {
        // Een database die de invuldienst heeft geopend, krijgt ook een tabblad
        val known = _state.value.tabs.map { it.uri }
        val extra = Session.vaults.map { it.uri.toString() }.filter { it !in known }
        if (extra.isNotEmpty()) setTabs(known + extra) else refreshTabs()
        if (_state.value.vaultUri.isEmpty() && extra.isNotEmpty()) {
            selectTab(extra.first())
            return
        }
        val open = vault
        val screen = _state.value.screen
        when {
            open == null && screen.needsVault() -> {
                val uri = _state.value.vaultUri
                update { copy(entries = emptyList(), groups = emptyList(), vaultName = "") }
                if (uri.isNotEmpty()) showUnlock(uri) else showStart()
            }
            open == null -> Unit
            screen is Screen.Unlock && screen.uri == open.uri.toString() -> showOpened(open)
            screen.needsVault() -> update {
                copy(entries = open.entries(), groups = open.groups(), trash = open.trash(), vaultName = open.name,
                    vaultUri = open.uri.toString())
            }
        }
    }

    private fun Screen.needsVault() = this is Screen.Entries || this is Screen.Detail || this is Screen.Edit ||
        this is Screen.Settings || this is Screen.ChangePassword || this is Screen.Trash || this is Screen.Health ||
        this is Screen.History

    // ------------------------------------------------------------- navigatie

    fun showStart() = update { copy(screen = Screen.Start, recent = prefs.recent(), error = "", merge = null) }

    fun showCreate() = update { copy(screen = Screen.Create, error = "") }

    fun showSettings() = update { copy(screen = Screen.Settings, error = "") }

    fun showEntries() = update { copy(screen = Screen.Entries, error = "") }

    fun showDetail(uuid: UUID) {
        markUsed(uuid)
        update { copy(screen = Screen.Detail(uuid), error = "") }
    }

    fun showHealth() = update { copy(screen = Screen.Health, error = "") }

    fun showHistory(uuid: UUID) = update { copy(screen = Screen.History(uuid), history = vault?.history(uuid) ?: emptyList(), error = "") }

    /** Gekopieerd of geopend: voor sorteren op "laatst gebruikt" (alleen op dit toestel). */
    fun markUsed(uuid: UUID) {
        prefs.markUsed(uuid.toString())
        update { copy(usedAt = prefs.usedAt()) }
    }

    fun showEdit(uuid: UUID?) = update { copy(screen = Screen.Edit(uuid), error = "") }

    fun showTrash() = update { copy(screen = Screen.Trash, trash = vault?.trash() ?: emptyList(), error = "") }

    fun showChangePassword() = update { copy(screen = Screen.ChangePassword, error = "", passwordChanged = false) }

    fun openGroup(uuid: UUID?) = update { copy(currentGroup = uuid) }

    /** Eén groep omhoog; false als je al in de hoofdgroep staat. */
    fun groupUp(): Boolean {
        val current = _state.value.currentGroup ?: return false
        val parent = _state.value.groups.firstOrNull { it.uuid == current }?.parent
        val root = vault?.rootUuid
        update { copy(currentGroup = if (parent == root) null else parent) }
        return true
    }

    fun showUnlock(uri: String) {
        val recent = prefs.find(uri)
        val available = BiometricVault.available(context)
        val status = if (available) BiometricVault.status(context, uri, prefs.biometricDays) else BiometricVault.Status.NONE
        if (status == BiometricVault.Status.EXPIRED) BiometricVault.forget(context, uri)
        update {
            copy(
                screen = Screen.Unlock(uri),
                error = "",
                merge = null,
                unlockKeyfile = recent?.keyfileUri ?: "",
                unlockKeyfileName = recent?.keyfileUri?.takeIf { it.isNotEmpty() }
                    ?.let { Vault.displayName(context, Uri.parse(it)) } ?: "",
                biometricAvailable = available,
                biometricStatus = if (status == BiometricVault.Status.EXPIRED) BiometricVault.Status.NONE else status,
                useBiometric = recent?.useBiometric ?: available,
            )
        }
    }

    fun setUseBiometric(value: Boolean) = update { copy(useBiometric = value) }

    // ------------------------------------------------------------- databases

    fun databaseChosen(uri: Uri) {
        persist(uri, write = true)
        switchTo(uri.toString())
    }

    /** Een database openen in een tabblad (een nieuw tabblad, of het bestaande als hij er al staat). De andere
     *  databases blijven open. */
    fun switchTo(uri: String) {
        val tabs = _state.value.tabs.map { it.uri }
        if (uri !in tabs) setTabs(tabs + uri)
        selectTab(uri)
    }

    fun setFavorite(uri: String, favorite: Boolean) {
        prefs.setFavorite(uri, favorite)
        update { copy(recent = prefs.recent()) }
    }

    fun persist(uri: Uri, write: Boolean) {
        val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or (if (write) Intent.FLAG_GRANT_WRITE_URI_PERMISSION else 0)
        try {
            context.contentResolver.takePersistableUriPermission(uri, flags)
        } catch (_: SecurityException) {
            // Sommige apps geven geen blijvende toegang; dan werkt het tot de app sluit
        }
    }

    fun keyfileChosen(uri: Uri) {
        persist(uri, write = false)
        update { copy(unlockKeyfile = uri.toString(), unlockKeyfileName = Vault.displayName(context, uri)) }
    }

    fun clearKeyfile() = update { copy(unlockKeyfile = "", unlockKeyfileName = "") }

    fun forgetRecent(uri: String) {
        prefs.forget(uri)
        BiometricVault.forget(context, uri)
        update { copy(recent = prefs.recent()) }
    }

    /** Herstelcode van het noodblad -> nieuw sleutelbestand op de gekozen plek. */
    fun restoreKeyfile(code: String, check: String, target: Uri): Boolean {
        val key = Keyfile.keyFromRecoveryCode(code, check) ?: return false
        persist(target, write = true)
        viewModelScope.launch(Dispatchers.IO) {
            try {
                Storage.write(context, target, Keyfile.xml(key))
                withContext(Dispatchers.Main) {
                    keyfileChosen(target)
                    update { copy(message = T("Sleutelbestand hersteld.", "Key file restored.")) }
                }
            } catch (e: Exception) {
                update { copy(error = e.message ?: "") }
            }
        }
        return true
    }

    // ------------------------------------------------------------- ontgrendelen

    fun unlockWithPassword(password: String) {
        val screen = _state.value.screen as? Screen.Unlock ?: return
        val keyfileUri = _state.value.unlockKeyfile
        if (password.isEmpty() && keyfileUri.isEmpty()) {
            update { copy(error = T("Vul je hoofdwachtwoord in.", "Enter your master password.")) }
            return
        }
        val wantsBiometric = _state.value.biometricAvailable && _state.value.useBiometric
        runBusy(T("Bezig met ontgrendelen…", "Unlocking…")) {
            val keyfile = if (keyfileUri.isNotEmpty()) Storage.read(context, Uri.parse(keyfileUri)) else null
            val secret = Secret(password, keyfile)
            val opened = Vault.open(context, Uri.parse(screen.uri), secret)
            withContext(Dispatchers.Main) {
                onOpened(opened, keyfileUri, wantsBiometric)
                if (wantsBiometric && _state.value.biometricStatus != BiometricVault.Status.VALID) {
                    enrollBiometric(screen.uri, secret)
                }
            }
        }
    }

    private fun enrollBiometric(uri: String, secret: Secret) {
        val prompt = biometricPrompt ?: return
        val cipher = try { BiometricVault.encryptCipher() } catch (e: Exception) { return }
        prompt(cipher, T("Vingerafdruk instellen voor NVict Pass", "Set up fingerprint for NVict Pass")) { authenticated ->
            try {
                BiometricVault.store(context, uri, authenticated, secret)
                update { copy(message = T("Ontgrendelen met vingerafdruk is ingesteld.", "Fingerprint unlock is set up.")) }
            } catch (e: Exception) {
                update { copy(message = T("Vingerafdruk instellen is niet gelukt.", "Setting up fingerprint failed.")) }
            }
        }
    }

    fun unlockWithBiometric() {
        val screen = _state.value.screen as? Screen.Unlock ?: return
        val prompt = biometricPrompt ?: return
        val cipher = BiometricVault.decryptCipher(context, screen.uri)
        if (cipher == null) {
            update {
                copy(
                    biometricStatus = BiometricVault.Status.NONE,
                    error = T("Ontgrendelen met vingerafdruk moet opnieuw worden ingesteld. Gebruik je hoofdwachtwoord.",
                        "Fingerprint unlock needs to be set up again. Use your master password."),
                )
            }
            return
        }
        prompt(cipher, T("Ontgrendel NVict Pass", "Unlock NVict Pass")) { authenticated ->
            val secret = BiometricVault.load(context, screen.uri, authenticated)
            if (secret == null) {
                update { copy(biometricStatus = BiometricVault.Status.NONE, error = T("Gebruik je hoofdwachtwoord.", "Use your master password.")) }
            } else {
                unlockWithSecret(screen.uri, secret)
            }
        }
    }

    private fun unlockWithSecret(uri: String, secret: Secret) {
        val recent = prefs.find(uri)
        runBusy(T("Bezig met ontgrendelen…", "Unlocking…")) {
            try {
                val opened = Vault.open(context, Uri.parse(uri), secret)
                withContext(Dispatchers.Main) { onOpened(opened, recent?.keyfileUri ?: "", true) }
            } catch (e: WrongKeyException) {
                BiometricVault.forget(context, uri)
                update {
                    copy(
                        biometricStatus = BiometricVault.Status.NONE,
                        error = T("Het hoofdwachtwoord is gewijzigd (misschien op een ander apparaat). Ontgrendel met het nieuwe wachtwoord.",
                            "The master password has changed (perhaps on another device). Unlock with the new password."),
                    )
                }
            }
        }
    }

    private fun onOpened(opened: Vault, keyfileUri: String, useBiometric: Boolean) {
        val uri = opened.uri.toString()
        prefs.remember(RecentDatabase(uri, opened.name, keyfileUri, useBiometric))
        seenVersion = Session.version.value + 1
        Session.open(context, opened)
        val tabs = _state.value.tabs.map { it.uri }
        setTabs(if (uri in tabs) tabs else tabs + uri)
        prefs.activeTab = uri
        update { copy(vaultUri = uri) }
        showOpened(opened)
    }

    private fun showOpened(opened: Vault) {
        update {
            copy(screen = Screen.Entries, vaultName = opened.name, vaultUri = opened.uri.toString(),
                entries = opened.entries(), groups = opened.groups(), trash = opened.trash(), recent = prefs.recent(), error = "")
        }
        refreshTabs()
    }

    // ------------------------------------------------------------- nieuwe database

    fun createDatabase(target: Uri, name: String, password: String, keyfileTarget: Uri?, key: ByteArray?, useBiometric: Boolean) {
        persist(target, write = true)
        keyfileTarget?.let { persist(it, write = true) }
        runBusy(T("Database maken…", "Creating database…")) {
            var keyfile: ByteArray? = null
            if (keyfileTarget != null && key != null) {
                keyfile = Keyfile.xml(key)
                Storage.write(context, keyfileTarget, keyfile)
            }
            val secret = Secret(password, keyfile)
            val created = Vault.create(context, target, name, secret)
            withContext(Dispatchers.Main) {
                update { copy(currentGroup = null) }
                onOpened(created, keyfileTarget?.toString() ?: "", useBiometric)
                if (useBiometric && BiometricVault.available(context)) enrollBiometric(target.toString(), secret)
            }
        }
    }

    // ------------------------------------------------------------- items

    fun entry(uuid: UUID): EntryItem? = vault?.get(uuid)

    fun save(uuid: UUID?, title: String, username: String, password: String, url: String,
             notes: String, fields: List<CustomField>, group: UUID?, icon: Int? = null,
             tags: List<String> = emptyList(), expiry: Expiry? = null, attachments: List<NewAttachment>? = null) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            val id = if (uuid == null) v.add(group, title, username, password, url, notes, fields, icon ?: 0, tags, expiry?.at,
                attachments ?: emptyList())
            else { v.update(uuid, title, username, password, url, notes, fields, group, icon, tags, expiry, attachments); uuid }
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update { copy(screen = Screen.Detail(id), message = T("Opgeslagen.", "Saved.")) }
            }
        }
    }

    fun delete(uuid: UUID) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            v.delete(uuid)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update { copy(screen = Screen.Entries, message = T("Naar de prullenbak verplaatst.", "Moved to the recycle bin.")) }
            }
        }
    }

    // ------------------------------------------------------------- groepen

    fun addGroup(name: String) {
        val v = vault ?: return
        val parent = _state.value.currentGroup
        runBusy(T("Opslaan…", "Saving…")) {
            v.addGroup(parent, name)
            withContext(Dispatchers.Main) { refreshLists(v); update { copy(message = T("Groep gemaakt.", "Group created.")) } }
        }
    }

    fun renameGroup(uuid: UUID, name: String) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            v.renameGroup(uuid, name)
            withContext(Dispatchers.Main) { refreshLists(v) }
        }
    }

    fun moveGroup(uuid: UUID, parent: UUID) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            v.moveGroup(uuid, parent)
            withContext(Dispatchers.Main) { refreshLists(v) }
        }
    }

    fun deleteGroup(uuid: UUID) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            val ok = v.deleteGroup(uuid)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                if (ok) {
                    if (_state.value.currentGroup == uuid) groupUp()
                    update { copy(message = T("Groep naar de prullenbak verplaatst.", "Group moved to the recycle bin.")) }
                }
            }
        }
    }

    // ------------------------------------------------------------- vastzetten, kleur, geschiedenis

    fun setEntryFavorite(uuid: UUID, favorite: Boolean) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            v.setFavorite(uuid, favorite)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update { copy(message = if (favorite) T("Bovenaan vastgezet.", "Pinned to the top.") else T("Losgemaakt.", "Unpinned.")) }
            }
        }
    }

    fun setGroupColor(uuid: UUID, color: String) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            v.setGroupColor(uuid, color)
            withContext(Dispatchers.Main) { refreshLists(v) }
        }
    }

    fun restoreVersion(uuid: UUID, index: Int) {
        val v = vault ?: return
        runBusy(T("Terugzetten…", "Restoring…")) {
            v.restoreVersion(uuid, index)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update { copy(screen = Screen.Detail(uuid), message = T("Versie teruggezet.", "Version restored.")) }
            }
        }
    }

    fun removePasskey(uuid: UUID) {
        val v = vault ?: return
        runBusy(T("Passkey weghalen…", "Removing passkey…")) {
            v.removePasskey(uuid)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update { copy(screen = Screen.Detail(uuid), message = T("Passkey weggehaald.", "Passkey removed.")) }
            }
        }
    }

    // ------------------------------------------------------------- importeren, exporteren, back-up

    fun importCsv(source: Uri) {
        val v = vault ?: return
        runBusy(T("Importeren…", "Importing…")) {
            val bytes = context.contentResolver.openInputStream(source)?.use { it.readBytes() }
                ?: throw StorageException(T("Het bestand kan niet worden geopend.", "The file cannot be opened."))
            val text = try {
                Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(bytes)).toString()
            } catch (_: java.nio.charset.CharacterCodingException) {
                String(bytes, charset("windows-1252"))
            }
            val parsed = try {
                Transfer.parseCsv(text)
            } catch (e: Transfer.ImportException) {
                throw StorageException(e.message ?: "")
            }
            if (parsed.records.isEmpty()) {
                throw StorageException(T("Er staan geen inloggegevens in dit bestand.", "There are no login details in this file."))
            }
            val day = java.time.LocalDate.now()
            val group = T("Geïmporteerd uit ${parsed.source} ${"%02d-%02d-%d".format(day.dayOfMonth, day.monthValue, day.year)}",
                "Imported from ${parsed.source} $day")
            val (added, skipped) = v.importRecords(parsed.records, group)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update {
                    copy(screen = Screen.Entries, currentGroup = null, message = T(
                        "$added items toegevoegd in '$group', $skipped overgeslagen (bestonden al). Verwijder het CSV-bestand: het is niet versleuteld.",
                        "$added items added to '$group', $skipped skipped (already existed). Delete the CSV file: it is not encrypted."))
                }
            }
        }
    }

    fun exportCsv(target: Uri) {
        val v = vault ?: return
        runBusy(T("Exporteren…", "Exporting…")) {
            val data = v.exportCsv().toByteArray(Charsets.UTF_8)
            context.contentResolver.openOutputStream(target, "wt")?.use { out ->
                out.write(byteArrayOf(0xEF.toByte(), 0xBB.toByte(), 0xBF.toByte()))
                out.write(data)
            } ?: throw StorageException(T("Kan het bestand niet schrijven.", "Cannot write the file."))
            update { copy(message = T("Geëxporteerd. Verwijder het bestand zodra je het niet meer nodig hebt.",
                "Exported. Delete the file as soon as you no longer need it.")) }
        }
    }

    /** Map voor de automatische back-up kiezen (null = uit); maakt meteen een eerste back-up. */
    fun setAutoBackupFolder(folder: Uri?) {
        if (folder == null) {
            prefs.autoBackupFolder = ""
            prefs.autoBackupError = ""
            update { copy(message = T("Automatische back-up staat uit.", "Automatic backup is off.")) }
            return
        }
        try {
            context.contentResolver.takePersistableUriPermission(folder,
                Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
        } catch (_: SecurityException) {
        }
        prefs.autoBackupFolder = folder.toString()
        val v = vault ?: return
        runBusy(T("Back-up maken…", "Making backup…")) {
            v.backupNow()
            val error = prefs.autoBackupError
            update {
                copy(message = if (error.isEmpty()) T("Back-up gemaakt. Voortaan na elke wijziging.", "Backup made. From now on after every change.")
                else T("Back-up niet gelukt: ", "Backup failed: ") + error)
            }
        }
    }

    // ------------------------------------------------------------- prullenbak

    fun restore(uuid: UUID) {
        val v = vault ?: return
        runBusy(T("Terugzetten…", "Restoring…")) {
            v.restore(uuid)
            withContext(Dispatchers.Main) { refreshLists(v); update { copy(message = T("Teruggezet.", "Restored.")) } }
        }
    }

    fun purge(uuid: UUID) {
        val v = vault ?: return
        runBusy(T("Verwijderen…", "Deleting…")) {
            v.purge(uuid)
            withContext(Dispatchers.Main) { refreshLists(v); update { copy(message = T("Definitief verwijderd.", "Permanently deleted.")) } }
        }
    }

    fun emptyTrash() {
        val v = vault ?: return
        runBusy(T("Prullenbak legen…", "Emptying recycle bin…")) {
            v.emptyTrash()
            withContext(Dispatchers.Main) { refreshLists(v); update { copy(message = T("De prullenbak is leeg.", "The recycle bin is empty.")) } }
        }
    }

    private fun refreshLists(v: Vault) {
        update { copy(entries = v.entries(), groups = v.groups(), trash = v.trash(), vaultName = v.name) }
        seenVersion = Session.version.value + 1 // eigen wijziging: niet nog eens verwerken
        Session.changed()
    }

    /** Database van het tabblad vooraan sluiten zonder dat [syncWithSession] er nog op reageert (wij kiezen zelf het
     *  volgende scherm). */
    private fun closeSession() {
        val uri = _state.value.vaultUri
        if (uri.isEmpty() || Session.get(uri) == null) return
        seenVersion = Session.version.value + 1
        Session.close(context, uri)
        refreshTabs()
    }

    // ------------------------------------------------------------- bijlagen

    /** Bijlage als tijdelijk bestand openen met een app naar keuze (gewist bij vergrendelen). */
    fun openAttachment(entry: UUID, name: String, onReady: (Intent) -> Unit) {
        val v = vault ?: return
        runBusy(T("Bijlage openen…", "Opening attachment…")) {
            val data = v.attachment(entry, name) ?: throw StorageException(T("Bijlage niet gevonden.", "Attachment not found."))
            val dir = File(Session.attachmentDir(context), entry.toString()).apply { mkdirs() }
            val file = File(dir, name.replace(Regex("""[\\/:*?"<>|]"""), "_").ifBlank { "bijlage" })
            file.writeBytes(data)
            val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", file)
            val ext = file.extension.lowercase()
            val mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext) ?: "application/octet-stream"
            val intent = Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            withContext(Dispatchers.Main) { onReady(Intent.createChooser(intent, name)) }
        }
    }

    /** Bijlage opslaan op een plek die de gebruiker kiest. */
    /** Bestand lezen om als bijlage toe te voegen (venster Bewerken); hooguit [MAX_ATTACHMENT] bytes. */
    fun readAttachment(uri: Uri, onRead: (String, ByteArray) -> Unit) {
        runBusy(T("Bijlage lezen…", "Reading attachment…")) {
            val name = Vault.displayName(context, uri).ifBlank { "bijlage" }
            val data = Storage.read(context, uri)
            if (data.size > MAX_ATTACHMENT) {
                throw StorageException(T("$name is groter dan 20 MB en kan niet als bijlage worden toegevoegd.",
                    "$name is larger than 20 MB and cannot be added as an attachment."))
            }
            withContext(Dispatchers.Main) { onRead(name, data) }
        }
    }

    fun saveAttachment(entry: UUID, name: String, target: Uri) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            val data = v.attachment(entry, name) ?: throw StorageException(T("Bijlage niet gevonden.", "Attachment not found."))
            Storage.write(context, target, data)
            update { copy(message = T("Bijlage opgeslagen.", "Attachment saved.")) }
        }
    }

    // ------------------------------------------------------------- hoofdwachtwoord wijzigen

    fun changePassword(current: String, newPassword: String) {
        val v = vault ?: return
        val uri = v.uri.toString()
        val keyfileUri = prefs.find(uri)?.keyfileUri ?: ""
        runBusy(T("Hoofdwachtwoord wijzigen…", "Changing master password…")) {
            val keyfile = if (keyfileUri.isNotEmpty()) Storage.read(context, Uri.parse(keyfileUri)) else null
            if (!v.matches(Secret(current, keyfile))) {
                update { copy(error = T("Het huidige hoofdwachtwoord klopt niet.", "The current master password is not correct.")) }
                return@runBusy
            }
            val secret = Secret(newPassword, keyfile)
            v.changePassword(secret)
            BiometricVault.forget(context, uri)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update { copy(passwordChanged = true, message = T("Het hoofdwachtwoord is gewijzigd.", "The master password has been changed.")) }
                if (prefs.find(uri)?.useBiometric == true && BiometricVault.available(context)) enrollBiometric(uri, secret)
            }
        }
    }

    // ------------------------------------------------------------- synchroniseren

    fun refresh(showResult: Boolean = false) {
        val v = vault ?: return
        if (_state.value.busy) return
        viewModelScope.launch(Dispatchers.IO) {
            Session.lock.withLock {
                try {
                    val result = v.refresh()
                    withContext(Dispatchers.Main) {
                        if (vault === v) {
                            refreshLists(v)
                            update {
                                copy(
                                    message = when {
                                        result?.changed == true -> T("Wijzigingen van een ander apparaat zijn opgehaald.", "Changes from another device were loaded.")
                                        showResult -> T("Alles is bijgewerkt.", "Everything is up to date.")
                                        else -> message
                                    },
                                )
                            }
                        }
                    }
                } catch (e: KeyChangedElsewhereException) {
                    withContext(Dispatchers.Main) { keyChanged() }
                } catch (e: Exception) {
                    if (showResult) update { copy(message = T("Bijwerken niet gelukt: ", "Update failed: ") + (e.message ?: "")) }
                }
            }
        }
    }

    private fun keyChanged() {
        val uri = vault?.uri?.toString() ?: _state.value.vaultUri
        closeSession()
        if (uri.isNotEmpty()) {
            BiometricVault.forget(context, uri)
            showUnlock(uri)
        }
        update {
            copy(error = T("Het hoofdwachtwoord van deze database is op een ander apparaat gewijzigd. Ontgrendel met het nieuwe wachtwoord.",
                "The master password of this database was changed on another device. Unlock with the new password."))
        }
    }

    // ------------------------------------------------------------- samenvoegen met een ander bestand

    fun mergeChosen(source: Uri) {
        if (vault == null) return
        if (source.toString() == _state.value.vaultUri) {
            update { copy(message = T("Dit is de database die nu open is. Kies het andere bestand.",
                "This is the database that is open now. Choose the other file.")) }
            return
        }
        update { copy(merge = MergeState(source, Vault.displayName(context, source))) }
        previewMerge(null)
    }

    fun mergeKeyfileChosen(keyfile: Uri?) = update {
        copy(merge = merge?.copy(keyfile = keyfile, keyfileName = keyfile?.let { Vault.displayName(context, it) } ?: ""))
    }

    fun mergeWithPassword(password: String) {
        val merge = _state.value.merge ?: return
        if (password.isEmpty() && merge.keyfile == null) {
            update { copy(merge = merge.copy(error = T("Vul het hoofdwachtwoord in.", "Enter the master password."))) }
            return
        }
        previewMerge(password)
    }

    fun cancelMerge() = update { copy(merge = null) }

    /** [password] null = met de sleutel van deze database proberen. */
    private fun previewMerge(password: String?) {
        val v = vault ?: return
        val request = _state.value.merge?.copy(askKey = false, error = "") ?: return
        update { copy(merge = request) }
        runBusy(T("Bestanden vergelijken…", "Comparing files…")) {
            try {
                val secret = password?.let { Secret(it, request.keyfile?.let { file -> Storage.read(context, file) }) }
                val preview = v.previewMerge(request.source, secret)
                // Intussen vergrendeld of geannuleerd: niets meer tonen
                update { if (merge === request) copy(merge = request.copy(preview = preview)) else this }
            } catch (e: WrongKeyException) {
                val error = if (password == null) "" else T("Het hoofdwachtwoord of het sleutelbestand klopt niet.",
                    "The master password or key file is not correct.")
                update { if (merge === request) copy(merge = request.copy(askKey = true, error = error)) else this }
            } catch (e: NotADatabaseException) {
                update { copy(merge = null, message = T("Dit bestand is geen KeePass-database of het is beschadigd.",
                    "This file is not a KeePass database or it is damaged.")) }
            } catch (e: Exception) {
                update { copy(merge = null) }
                throw e
            }
        }
    }

    fun confirmMerge() {
        val v = vault ?: return
        val request = _state.value.merge ?: return
        val preview = request.preview ?: return
        update { copy(merge = null) }
        runBusy(T("Samenvoegen…", "Merging…")) {
            v.merge(preview)
            withContext(Dispatchers.Main) {
                refreshLists(v)
                update {
                    copy(message = T(
                        "Samengevoegd: ${preview.added.size} nieuw, ${preview.changed.size} gewijzigd, ${preview.removed.size} verwijderd. " +
                            "${request.name} is niet meer nodig; dat bestand kun je zelf verwijderen.",
                        "Merged: ${preview.added.size} new, ${preview.changed.size} changed, ${preview.removed.size} deleted. " +
                            "${request.name} is no longer needed; you can delete that file yourself."))
                }
            }
        }
    }

    // ------------------------------------------------------------- vergrendelen

    /** Alleen de database vooraan vergrendelen. */
    fun lockVault() {
        val uri = _state.value.vaultUri
        closeSession()
        groupByTab.remove(uri)
        update { copy(entries = emptyList(), groups = emptyList(), vaultName = "", currentGroup = null) }
        if (uri.isNotEmpty()) showUnlock(uri) else showStart()
    }

    /** Alle open databases vergrendelen. */
    fun lockAll() {
        val uri = _state.value.vaultUri
        seenVersion = Session.version.value + 1
        Session.close(context)
        groupByTab.clear()
        update { copy(entries = emptyList(), groups = emptyList(), vaultName = "", currentGroup = null) }
        refreshTabs()
        if (uri.isNotEmpty()) showUnlock(uri) else showStart()
    }

    /** Aantal open databases (voor het menu Vergrendelen). */
    fun openCount(): Int = Session.vaults.size

    /** Terug in beeld: kijken of een ander apparaat iets heeft gewijzigd. */
    fun onForeground() {
        if (vault != null) refresh()
    }

    // ------------------------------------------------------------- hulp

    private fun runBusy(text: String, job: suspend () -> Unit) {
        if (_state.value.busy) return
        update { copy(busy = true, busyText = text, error = "") }
        viewModelScope.launch(Dispatchers.IO) {
            Session.lock.withLock {
                try {
                    job()
                } catch (e: WrongKeyException) {
                    update { copy(error = T("Het hoofdwachtwoord of het sleutelbestand klopt niet.", "The master password or key file is not correct.")) }
                } catch (e: NotADatabaseException) {
                    update { copy(error = T("Dit bestand is geen KeePass-database of het is beschadigd.", "This file is not a KeePass database or it is damaged.")) }
                } catch (e: KeyChangedElsewhereException) {
                    withContext(Dispatchers.Main) { keyChanged() }
                } catch (e: StorageException) {
                    update { copy(error = e.message ?: "", message = e.message ?: "") }
                } catch (e: Exception) {
                    update { copy(error = T("Er ging iets mis: ", "Something went wrong: ") + (e.message ?: e.javaClass.simpleName)) }
                } finally {
                    update { copy(busy = false, busyText = "") }
                }
            }
        }
    }
}
