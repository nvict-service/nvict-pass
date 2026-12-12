package nl.nvict.pass.ui

import android.app.Application
import android.content.Intent
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.KeyChangedElsewhereException
import nl.nvict.pass.data.Keyfile
import nl.nvict.pass.data.NotADatabaseException
import nl.nvict.pass.data.Prefs
import nl.nvict.pass.data.RecentDatabase
import nl.nvict.pass.data.Secret
import nl.nvict.pass.data.Storage
import nl.nvict.pass.data.StorageException
import nl.nvict.pass.data.T
import nl.nvict.pass.data.Vault
import nl.nvict.pass.data.WrongKeyException
import nl.nvict.pass.security.BiometricVault
import java.util.UUID
import javax.crypto.Cipher

sealed class Screen {
    data object Start : Screen()
    data class Unlock(val uri: String) : Screen()
    data object Create : Screen()
    data object Entries : Screen()
    data class Edit(val uuid: UUID?) : Screen()
    data object Settings : Screen()
}

data class UiState(
    val screen: Screen = Screen.Start,
    val recent: List<RecentDatabase> = emptyList(),
    val vaultName: String = "",
    val entries: List<EntryItem> = emptyList(),
    val busy: Boolean = false,
    val busyText: String = "",
    val error: String = "",
    val message: String = "",
    val unlockKeyfile: String = "",
    val unlockKeyfileName: String = "",
    val biometricStatus: BiometricVault.Status = BiometricVault.Status.NONE,
    val biometricAvailable: Boolean = false,
    val useBiometric: Boolean = false,
)

class MainViewModel(app: Application) : AndroidViewModel(app) {
    private val context get() = getApplication<Application>()
    val prefs = Prefs(app)
    private val _state = MutableStateFlow(UiState(recent = prefs.recent()))
    val state: StateFlow<UiState> = _state

    private var vault: Vault? = null
    private val lock = Mutex()
    private var backgroundSince = 0L

    /** Wordt door de activiteit gezet om biometrie te tonen (heeft een FragmentActivity nodig). */
    var biometricPrompt: ((cipher: Cipher, title: String, onSuccess: (Cipher) -> Unit) -> Unit)? = null

    init {
        prefs.recent().firstOrNull()?.let { showUnlock(it.uri) }
    }

    private fun update(block: UiState.() -> UiState) {
        _state.update { it.block() }
    }

    fun clearMessage() = update { copy(message = "") }

    // ------------------------------------------------------------- navigatie

    fun showStart() = update { copy(screen = Screen.Start, recent = prefs.recent(), error = "") }

    fun showCreate() = update { copy(screen = Screen.Create, error = "") }

    fun showSettings() = update { copy(screen = Screen.Settings) }

    fun showEntries() = update { copy(screen = Screen.Entries) }

    fun showEdit(uuid: UUID?) = update { copy(screen = Screen.Edit(uuid), error = "") }

    fun showUnlock(uri: String) {
        val recent = prefs.find(uri)
        val available = BiometricVault.available(context)
        var status = if (available) BiometricVault.status(context, uri, prefs.biometricDays) else BiometricVault.Status.NONE
        if (status == BiometricVault.Status.EXPIRED) BiometricVault.forget(context, uri)
        update {
            copy(
                screen = Screen.Unlock(uri),
                error = "",
                unlockKeyfile = recent?.keyfileUri ?: "",
                unlockKeyfileName = recent?.keyfileUri?.takeIf { it.isNotEmpty() }
                    ?.let { Vault.displayName(context, Uri.parse(it)) } ?: "",
                biometricAvailable = available,
                biometricStatus = status,
                useBiometric = recent?.useBiometric ?: available,
            )
        }
    }

    fun setUseBiometric(value: Boolean) = update { copy(useBiometric = value) }

    // ------------------------------------------------------------- bestanden kiezen

    fun persist(uri: Uri, write: Boolean) {
        val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or (if (write) Intent.FLAG_GRANT_WRITE_URI_PERMISSION else 0)
        try {
            context.contentResolver.takePersistableUriPermission(uri, flags)
        } catch (_: SecurityException) {
            // Sommige apps geven geen blijvende toegang; dan werkt het tot de app sluit
        }
    }

    fun databaseChosen(uri: Uri) {
        persist(uri, write = true)
        showUnlock(uri.toString())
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
        val screen = Screen.Unlock(uri)
        run {
            val recent = prefs.find(screen.uri)
            runBusy(T("Bezig met ontgrendelen…", "Unlocking…")) {
                try {
                    val opened = Vault.open(context, Uri.parse(screen.uri), secret)
                    withContext(Dispatchers.Main) { onOpened(opened, recent?.keyfileUri ?: "", true) }
                } catch (e: WrongKeyException) {
                    BiometricVault.forget(context, screen.uri)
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
    }

    private fun onOpened(opened: Vault, keyfileUri: String, useBiometric: Boolean) {
        vault = opened
        prefs.remember(RecentDatabase(opened.uri.toString(), opened.name, keyfileUri, useBiometric))
        update { copy(screen = Screen.Entries, vaultName = opened.name, entries = opened.entries(), recent = prefs.recent(), error = "") }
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
                onOpened(created, keyfileTarget?.toString() ?: "", useBiometric)
                if (useBiometric && BiometricVault.available(context)) enrollBiometric(target.toString(), secret)
            }
        }
    }

    // ------------------------------------------------------------- items

    fun entry(uuid: UUID): EntryItem? = vault?.get(uuid)

    fun save(uuid: UUID?, title: String, username: String, password: String, url: String) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            if (uuid == null) v.add(title, username, password, url) else v.update(uuid, title, username, password, url)
            withContext(Dispatchers.Main) {
                update { copy(screen = Screen.Entries, entries = v.entries(), message = T("Opgeslagen.", "Saved.")) }
            }
        }
    }

    fun delete(uuid: UUID) {
        val v = vault ?: return
        runBusy(T("Opslaan…", "Saving…")) {
            v.delete(uuid)
            withContext(Dispatchers.Main) {
                update { copy(screen = Screen.Entries, entries = v.entries(), message = T("Verwijderd.", "Deleted.")) }
            }
        }
    }

    fun refresh(showResult: Boolean = false) {
        val v = vault ?: return
        if (_state.value.busy) return
        viewModelScope.launch(Dispatchers.IO) {
            lock.withLock {
                try {
                    val result = v.refresh()
                    withContext(Dispatchers.Main) {
                        if (vault === v) {
                            update {
                                copy(
                                    entries = v.entries(),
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
        lockVault()
        update {
            copy(error = T("Het hoofdwachtwoord van deze database is op een ander apparaat gewijzigd. Ontgrendel met het nieuwe wachtwoord.",
                "The master password of this database was changed on another device. Unlock with the new password."))
        }
    }

    // ------------------------------------------------------------- vergrendelen

    fun lockVault() {
        val uri = vault?.uri?.toString()
        vault = null
        update { copy(entries = emptyList(), vaultName = "") }
        if (uri != null) showUnlock(uri) else showStart()
    }

    fun onBackground() {
        backgroundSince = System.currentTimeMillis()
    }

    fun onForeground() {
        if (vault != null && backgroundSince > 0) {
            val minutes = prefs.autolockMinutes
            val away = System.currentTimeMillis() - backgroundSince
            if (minutes == 0 || away > minutes * 60_000L) {
                lockVault()
            } else {
                refresh()
            }
        }
        backgroundSince = 0
    }

    // ------------------------------------------------------------- hulp

    private fun runBusy(text: String, job: suspend () -> Unit) {
        if (_state.value.busy) return
        update { copy(busy = true, busyText = text, error = "") }
        viewModelScope.launch(Dispatchers.IO) {
            lock.withLock {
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
