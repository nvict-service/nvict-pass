package nl.nvict.pass.passkey

import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.compose.setContent
import androidx.annotation.RequiresApi
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.credentials.CreatePublicKeyCredentialRequest
import androidx.credentials.CreatePublicKeyCredentialResponse
import androidx.credentials.GetCredentialResponse
import androidx.credentials.GetPublicKeyCredentialOption
import androidx.credentials.PublicKeyCredential
import androidx.credentials.exceptions.CreateCredentialCancellationException
import androidx.credentials.exceptions.CreateCredentialUnknownException
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialUnknownException
import androidx.credentials.exceptions.domerrors.InvalidStateError
import androidx.credentials.exceptions.publickeycredential.CreatePublicKeyCredentialDomException
import androidx.credentials.provider.PendingIntentHandler
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Passkeys
import nl.nvict.pass.data.Prefs
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.T
import nl.nvict.pass.data.Vault
import nl.nvict.pass.ui.EntryIcon
import nl.nvict.pass.ui.Logo
import nl.nvict.pass.ui.NVictTheme
import nl.nvict.pass.ui.QuickUnlock
import nl.nvict.pass.ui.followScreenCapture
import nl.nvict.pass.ui.hostOf
import org.json.JSONObject
import java.util.UUID

/**
 * Passkey opslaan of ermee aanmelden, gestart door Android (zie [PasskeyService]): zo nodig eerst ontgrendelen, dan
 * bevestigen. Bij een gewone app (geen vertrouwde browser) vraagt het scherm eerst of je die app vertrouwt.
 */
@RequiresApi(Build.VERSION_CODES.UPSIDE_DOWN_CAKE)
class PasskeyActivity : FragmentActivity() {
    private lateinit var prefs: Prefs
    private val busy = mutableStateOf(false)
    private val error = mutableStateOf("")
    private var fatal by mutableStateOf<String?>(null)
    private var mode = MODE_GET
    private var entryId: UUID? = null
    private var caller: Caller? = null
    private var requestJson = "{}"
    private var clientDataHash: ByteArray? = null
    private val unlock by lazy { QuickUnlock(this, prefs, busy, error) { subtitle() } }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        followScreenCapture()
        prefs = Prefs(this)
        mode = intent.getStringExtra(EXTRA_MODE) ?: MODE_GET
        entryId = intent.getStringExtra(EXTRA_ENTRY)?.let { runCatching { UUID.fromString(it) }.getOrNull() }
        setResult(RESULT_CANCELED)
        try {
            if (mode == MODE_CREATE) {
                val request = PendingIntentHandler.retrieveProviderCreateCredentialRequest(intent)
                    ?: throw Passkeys.PasskeyException(T("Geen verzoek ontvangen.", "No request received."))
                val call = request.callingRequest as? CreatePublicKeyCredentialRequest
                    ?: throw Passkeys.PasskeyException(T("Alleen passkeys.", "Passkeys only."))
                requestJson = call.requestJson
                caller = Caller.resolve(this, request.callingAppInfo)
                clientDataHash = if (caller?.isBrowser == true) call.clientDataHash else null
            } else {
                val request = PendingIntentHandler.retrieveProviderGetCredentialRequest(intent)
                    ?: throw Passkeys.PasskeyException(T("Geen verzoek ontvangen.", "No request received."))
                val option = request.credentialOptions.filterIsInstance<GetPublicKeyCredentialOption>().firstOrNull()
                    ?: throw Passkeys.PasskeyException(T("Alleen passkeys.", "Passkeys only."))
                requestJson = option.requestJson
                caller = Caller.resolve(this, request.callingAppInfo)
                clientDataHash = if (caller?.isBrowser == true) option.clientDataHash else null
            }
        } catch (e: Exception) {
            fatal = e.message ?: e.javaClass.simpleName
        }
        setContent {
            NVictTheme {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    Box(Modifier.safeDrawingPadding().imePadding()) { Content() }
                }
            }
        }
    }

    /** De website: bij een browser het echte domein, bij een app de relying party uit het verzoek (niet te controleren). */
    private fun host(): String {
        caller?.webHost?.let { return it }
        val json = JSONObject(requestJson)
        val rp = if (mode == MODE_CREATE) json.optJSONObject("rp")?.optString("id") else json.optString("rpId")
        return rp?.takeIf { it.isNotBlank() }?.lowercase() ?: throw Passkeys.PasskeyException(T("Onbekende website.", "Unknown website."))
    }

    private fun subtitle(): String = try {
        val c = caller
        if (c == null) "" else if (c.isBrowser) host() else "${host()} · ${c.label}"
    } catch (_: Exception) {
        ""
    }

    @Composable
    private fun Content() {
        val version by Session.version.collectAsState()
        val vaults = remember(version) { Session.vaults }
        val problem = fatal
        when {
            problem != null -> Problem(problem)
            vaults.isEmpty() -> unlock.Pane(onCancel = ::cancel)
            mode == MODE_CREATE -> CreatePane(vaults.first())   // nieuwe passkey: in de database vooraan
            else -> GetPane(vaults)
        }
        if (busy.value) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        }
    }

    // ------------------------------------------------------------- opslaan

    @Composable
    private fun CreatePane(vault: Vault) {
        val c = caller ?: return
        val info = remember {
            try {
                val host = host()
                val rpId = Passkeys.checkRpId(Passkeys.creationRpId(requestJson, host), host)
                val user = JSONObject(requestJson).optJSONObject("user")
                Triple(rpId, user?.optString("name")?.ifBlank { user.optString("displayName") } ?: "", null as String?)
            } catch (e: Exception) {
                Triple("", "", e.message ?: e.javaClass.simpleName)
            }
        }
        val (rpId, username, problem) = info
        if (problem != null) { Problem(problem); return }
        val candidates = remember(vault) {
            vault.entries().filter { e ->
                val h = hostOf(e.url).lowercase()
                h.isNotEmpty() && (h == rpId || h.endsWith(".$rpId") || rpId.endsWith(".$h"))
            }
        }
        var target by remember { mutableStateOf(candidates.firstOrNull { username.isNotBlank() && it.username == username && it.passkeyRp.isEmpty() }?.uuid) }

        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Header(T("Passkey opslaan?", "Save passkey?"), rpId)
            Text(T("$rpId wil een passkey maken" + (if (username.isNotBlank()) " voor $username" else "") +
                ", zodat je voortaan zonder wachtwoord inlogt.",
                "$rpId wants to create a passkey" + (if (username.isNotBlank()) " for $username" else "") +
                    " so you can sign in without a password from now on."))
            if (!c.isBrowser) AppWarning(c, rpId)
            Choice(target == null, T("Als nieuw item in de groep 'Passkeys'", "As a new item in the group 'Passkeys'")) { target = null }
            if (candidates.isNotEmpty()) {
                Text(T("Of toevoegen aan een bestaand item:", "Or add to an existing item:"), style = MaterialTheme.typography.labelLarge)
                candidates.forEach { e ->
                    Choice(target == e.uuid, e.title + (if (e.username.isNotBlank()) " · ${e.username}" else "") +
                        (if (e.passkeyRp.isNotEmpty()) T(" (passkey wordt vervangen)", " (passkey will be replaced)") else "")) { target = e.uuid }
                }
            }
            Text(T("De passkey staat versleuteld in je kluis en werkt ook in NVict Pass op je pc en in KeePassXC.",
                "The passkey is stored encrypted in your vault and also works in NVict Pass on your PC and in KeePassXC."),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (error.value.isNotEmpty()) Text(error.value, color = MaterialTheme.colorScheme.error)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(onClick = ::cancel) { Text(T("Annuleren", "Cancel")) }
                Button(onClick = { save(vault, rpId, target) }, enabled = !busy.value) { Text(T("Opslaan", "Save")) }
            }
        }
    }

    private fun save(vault: Vault, rpId: String, target: UUID?) {
        val c = caller ?: return
        if (busy.value) return
        busy.value = true
        error.value = ""
        lifecycleScope.launch(Dispatchers.IO) {
            try {
                val stored = vault.passkeys().filter { it.rpId.equals(rpId, ignoreCase = true) }
                if (Passkeys.excluded(requestJson, stored)) {
                    withContext(Dispatchers.Main) {
                        val result = Intent()
                        PendingIntentHandler.setCreateCredentialException(result, CreatePublicKeyCredentialDomException(
                            InvalidStateError(), T("Deze passkey staat al in NVict Pass.", "This passkey is already in NVict Pass.")))
                        setResult(RESULT_OK, result)
                        finish()
                    }
                    return@launch
                }
                val reg = Passkeys.register(requestJson, c.origin, host(), clientDataHash)
                val url = if (c.isBrowser) c.origin else "https://${reg.rpId}"
                Session.lock.withLock { vault.addPasskey(reg, url, target, if (c.isBrowser) null else c.appId) }
                withContext(Dispatchers.Main) {
                    Session.changed()
                    val result = Intent()
                    PendingIntentHandler.setCreateCredentialResponse(result, CreatePublicKeyCredentialResponse(reg.responseJson))
                    setResult(RESULT_OK, result)
                    Toast.makeText(this@PasskeyActivity, T("Passkey opgeslagen in NVict Pass.", "Passkey saved in NVict Pass."), Toast.LENGTH_SHORT).show()
                    finish()
                }
            } catch (e: Exception) {
                error.value = T("Opslaan is niet gelukt: ", "Saving failed: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy.value = false
            }
        }
    }

    // ------------------------------------------------------------- aanmelden

    @Composable
    private fun GetPane(vaults: List<Vault>) {
        val c = caller ?: return
        // Elke passkey hoort bij één database; aanmelden en "app vertrouwen" gaan naar die database
        val owners = remember(vaults) { vaults.flatMap { v -> v.passkeys().map { it.entryUuid to v } }.toMap() }
        val info = remember(vaults) {
            try {
                val (rpId, found) = Passkeys.matching(requestJson, host(), vaults.flatMap { it.passkeys() })
                Triple(rpId, found, null as String?)
            } catch (e: Exception) {
                Triple("", emptyList<Passkeys.Stored>(), e.message ?: e.javaClass.simpleName)
            }
        }
        val (rpId, found, problem) = info
        if (problem != null) { Problem(problem); return }
        var confirming by remember { mutableStateOf<Passkeys.Stored?>(null) }
        val direct = entryId?.let { id -> found.firstOrNull { it.entryUuid == id } }
        LaunchedEffect(direct) {
            val vault = direct?.let { owners[it.entryUuid] }
            if (direct != null && vault != null) {
                if (c.isBrowser || c.appId in vault.passkeyApps(direct.entryUuid)) use(vault, rpId, direct, rememberApp = false)
                else confirming = direct
            }
        }

        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Header(T("Aanmelden met passkey", "Sign in with passkey"), rpId)
            if (found.isEmpty()) {
                Text(T("Er staat geen passkey voor $rpId in deze kluis.", "There is no passkey for $rpId in this vault."))
                TextButton(onClick = ::cancel) { Text(T("Sluiten", "Close")) }
                return@Column
            }
            if (!c.isBrowser) AppWarning(c, rpId)
            Text(T("Kies met welke passkey je wilt aanmelden:", "Choose which passkey to sign in with:"))
            val items = remember(owners, found) {
                found.associateWith { p -> owners[p.entryUuid]?.entries()?.firstOrNull { it.uuid == p.entryUuid } }
            }
            found.forEach { p ->
                val vault = owners[p.entryUuid] ?: return@forEach
                PasskeyRow(p, items[p]) {
                    if (c.isBrowser || c.appId in vault.passkeyApps(p.entryUuid)) use(vault, rpId, p, rememberApp = false)
                    else confirming = p
                }
            }
            if (error.value.isNotEmpty()) Text(error.value, color = MaterialTheme.colorScheme.error)
            TextButton(onClick = ::cancel) { Text(T("Annuleren", "Cancel")) }
        }
        confirming?.let { p ->
            AlertDialog(
                onDismissRequest = { confirming = null },
                icon = { Icon(Icons.Default.Warning, null) },
                title = { Text(T("App vertrouwen?", "Trust this app?")) },
                text = {
                    Text(T("${c.label} wil met jouw passkey inloggen bij $rpId. NVict Pass kan zonder internet niet " +
                        "controleren of deze app echt bij $rpId hoort. Ga alleen door als je deze app vertrouwt; NVict Pass " +
                        "onthoudt je keuze voor deze passkey.",
                        "${c.label} wants to sign in to $rpId with your passkey. Without internet NVict Pass cannot check " +
                            "whether this app really belongs to $rpId. Only continue if you trust this app; NVict Pass remembers " +
                            "your choice for this passkey."))
                },
                confirmButton = { TextButton(onClick = { confirming = null; owners[p.entryUuid]?.let { use(it, rpId, p, rememberApp = true) } }) {
                    Text(T("Vertrouwen en aanmelden", "Trust and sign in")) } },
                dismissButton = { TextButton(onClick = { confirming = null }) { Text(T("Annuleren", "Cancel")) } },
            )
        }
    }

    private fun use(vault: Vault, rpId: String, passkey: Passkeys.Stored, rememberApp: Boolean) {
        val c = caller ?: return
        if (busy.value) return
        busy.value = true
        error.value = ""
        lifecycleScope.launch(Dispatchers.IO) {
            try {
                val json = Passkeys.assertion(requestJson, c.origin, rpId, passkey, clientDataHash)
                if (rememberApp) Session.lock.withLock { vault.allowPasskeyApp(passkey.entryUuid, c.appId) }
                prefs.markUsed(passkey.entryUuid.toString())
                withContext(Dispatchers.Main) {
                    if (rememberApp) Session.changed()
                    val result = Intent()
                    PendingIntentHandler.setGetCredentialResponse(result, GetCredentialResponse(PublicKeyCredential(json)))
                    setResult(RESULT_OK, result)
                    finish()
                }
            } catch (e: Exception) {
                error.value = T("Aanmelden is niet gelukt: ", "Sign-in failed: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy.value = false
            }
        }
    }

    // ------------------------------------------------------------- afsluiten en onderdelen

    private fun cancel() {
        val result = Intent()
        if (mode == MODE_CREATE) PendingIntentHandler.setCreateCredentialException(result, CreateCredentialCancellationException())
        else PendingIntentHandler.setGetCredentialException(result, GetCredentialCancellationException())
        setResult(RESULT_OK, result)
        finish()
    }

    private fun fail(message: String) {
        val result = Intent()
        if (mode == MODE_CREATE) PendingIntentHandler.setCreateCredentialException(result, CreateCredentialUnknownException(message))
        else PendingIntentHandler.setGetCredentialException(result, GetCredentialUnknownException(message))
        setResult(RESULT_OK, result)
        finish()
    }

    @Composable
    private fun Problem(message: String) {
        Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Header(T("Passkey", "Passkey"), "")
            Text(message, color = MaterialTheme.colorScheme.error)
            TextButton(onClick = { fail(message) }) { Text(T("Sluiten", "Close")) }
        }
    }

    @Composable
    private fun AppWarning(c: Caller, rpId: String) {
        Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
            Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Default.Warning, null, tint = MaterialTheme.colorScheme.onErrorContainer)
                Spacer(Modifier.width(10.dp))
                Text(T("Gevraagd door de app ${c.label}. NVict Pass kan zonder internet niet controleren of deze app bij " +
                    "$rpId hoort. Ga alleen door als je de app vertrouwt.",
                    "Requested by the app ${c.label}. Without internet NVict Pass cannot check whether this app belongs to " +
                        "$rpId. Only continue if you trust the app."),
                    color = MaterialTheme.colorScheme.onErrorContainer, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }

    @Composable
    private fun Header(title: String, subtitle: String) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Logo(40)
            Spacer(Modifier.width(12.dp))
            Column {
                Text(title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                if (subtitle.isNotBlank()) Text(subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
            }
        }
    }

    @Composable
    private fun Choice(selected: Boolean, text: String, onClick: () -> Unit) {
        Row(Modifier.fillMaxWidth().clickable(onClick = onClick), verticalAlignment = Alignment.CenterVertically) {
            RadioButton(selected = selected, onClick = onClick)
            Text(text, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
    }

    @Composable
    private fun PasskeyRow(passkey: Passkeys.Stored, item: EntryItem?, onClick: () -> Unit) {
        Card(
            Modifier.fillMaxWidth().clickable(onClick = onClick),
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
            shape = RoundedCornerShape(14.dp),
        ) {
            Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                if (item != null) EntryIcon(item, 40) else Icon(Icons.Default.Key, null)
                Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f)) {
                    Text(passkey.username.ifBlank { T("(geen gebruikersnaam)", "(no username)") }, fontWeight = FontWeight.SemiBold,
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(passkey.title.ifBlank { passkey.rpId }, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Icon(Icons.Default.Key, null, tint = MaterialTheme.colorScheme.primary)
            }
        }
    }

    companion object {
        const val EXTRA_MODE = "nl.nvict.pass.passkey.MODE"
        const val EXTRA_ENTRY = "nl.nvict.pass.passkey.ENTRY"
        const val MODE_CREATE = "create"
        const val MODE_GET = "get"
    }
}
