package nl.nvict.pass.autofill

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.WindowManager
import android.view.autofill.AutofillId
import android.view.autofill.AutofillManager
import android.widget.Toast
import androidx.activity.compose.setContent
import androidx.biometric.BiometricPrompt
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Prefs
import nl.nvict.pass.data.RecentDatabase
import nl.nvict.pass.data.Secret
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.Storage
import nl.nvict.pass.data.T
import nl.nvict.pass.data.Vault
import nl.nvict.pass.data.WrongKeyException
import nl.nvict.pass.security.BiometricVault
import nl.nvict.pass.ui.Avatar
import nl.nvict.pass.ui.GroupPicker
import nl.nvict.pass.ui.Logo
import nl.nvict.pass.ui.NVictColors
import nl.nvict.pass.ui.NVictTheme
import nl.nvict.pass.ui.PasswordField
import nl.nvict.pass.ui.hostOf
import java.util.Locale
import java.util.UUID

/**
 * Scherm van de invuldienst: ontgrendelen, een item kiezen om in te vullen, of
 * nieuwe inloggegevens opslaan. Gebruikt dezelfde geopende database als de app.
 */
class AutofillActivity : FragmentActivity() {
    private lateinit var prefs: Prefs
    private lateinit var form: LoginForm
    private var mode = MODE_PICK

    private val busy = mutableStateOf(false)
    private val error = mutableStateOf("")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        prefs = Prefs(this)
        mode = intent.getStringExtra(EXTRA_MODE) ?: MODE_PICK
        @Suppress("DEPRECATION")
        form = LoginForm(
            usernameIds = intent.getParcelableArrayListExtra<AutofillId>(EXTRA_USERNAME_IDS) ?: arrayListOf(),
            passwordIds = intent.getParcelableArrayListExtra<AutofillId>(EXTRA_PASSWORD_IDS) ?: arrayListOf(),
            webDomain = intent.getStringExtra(EXTRA_DOMAIN),
            packageName = intent.getStringExtra(EXTRA_PACKAGE) ?: "",
            windowTitle = intent.getStringExtra(EXTRA_TITLE) ?: "",
            username = intent.getStringExtra(EXTRA_USERNAME),
            password = intent.getStringExtra(EXTRA_PASSWORD),
        )
        setResult(RESULT_CANCELED)
        setContent {
            NVictTheme {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    Box(Modifier.safeDrawingPadding().imePadding()) { Content() }
                }
            }
        }
    }

    @Composable
    private fun Content() {
        val version by Session.version.collectAsState()
        val vault = remember(version) { Session.vault }
        if (vault == null) UnlockPane() else if (mode == MODE_SAVE) SavePane(vault) else PickPane(vault)
        if (busy.value) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        }
    }

    // ------------------------------------------------------------- ontgrendelen

    @Composable
    private fun UnlockPane() {
        val recent = remember { prefs.recent() }
        var chosen by remember { mutableStateOf(recent.firstOrNull()) }
        var password by remember { mutableStateOf("") }
        var menu by remember { mutableStateOf(false) }
        val db = chosen
        val biometric = db != null && BiometricVault.available(this) &&
            BiometricVault.status(this, db.uri, prefs.biometricDays) == BiometricVault.Status.VALID
        LaunchedEffect(db?.uri) { if (biometric && db != null) unlockWithBiometric(db) }

        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Header(T("Ontgrendel NVict Pass", "Unlock NVict Pass"), subtitle())
            if (db == null) {
                Text(T("Open NVict Pass eerst één keer en kies je database.", "Open NVict Pass once first and choose your database."))
                Button(onClick = { finish() }) { Text(T("Sluiten", "Close")) }
                return@Column
            }
            Box {
                OutlinedButton(onClick = { menu = true }, enabled = recent.size > 1, modifier = Modifier.fillMaxWidth()) {
                    Text(db.name.ifBlank { T("Database", "Database") }, modifier = Modifier.weight(1f), maxLines = 1,
                        overflow = TextOverflow.Ellipsis)
                }
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    recent.sortedByDescending { it.favorite }.forEach { item ->
                        DropdownMenuItem(text = { Text((if (item.favorite) "★ " else "") + item.name.ifBlank { "Database" }) },
                            onClick = { menu = false; chosen = item; error.value = "" })
                    }
                }
            }
            if (biometric) {
                Button(onClick = { unlockWithBiometric(db) }, modifier = Modifier.fillMaxWidth().height(52.dp)) {
                    Icon(Icons.Default.Fingerprint, null)
                    Spacer(Modifier.width(8.dp))
                    Text(T("Ontgrendel met vingerafdruk", "Unlock with fingerprint"))
                }
            }
            PasswordField(password, { password = it; error.value = "" }, T("Hoofdwachtwoord", "Master password"),
                onDone = { unlockWithPassword(db, password) })
            ErrorLine()
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(onClick = { finish() }) { Text(T("Annuleren", "Cancel")) }
                Button(onClick = { unlockWithPassword(db, password) }, enabled = !busy.value) { Text(T("Ontgrendelen", "Unlock")) }
            }
        }
    }

    private fun unlockWithPassword(db: RecentDatabase, password: String) {
        if (password.isEmpty() && db.keyfileUri.isEmpty()) {
            error.value = T("Vul je hoofdwachtwoord in.", "Enter your master password.")
            return
        }
        open(db) {
            val keyfile = if (db.keyfileUri.isNotEmpty()) Storage.read(this, Uri.parse(db.keyfileUri)) else null
            Secret(password, keyfile)
        }
    }

    private fun unlockWithBiometric(db: RecentDatabase) {
        val cipher = BiometricVault.decryptCipher(this, db.uri) ?: run {
            error.value = T("Gebruik je hoofdwachtwoord.", "Use your master password.")
            return
        }
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                val authenticated = result.cryptoObject?.cipher ?: return
                val secret = BiometricVault.load(this@AutofillActivity, db.uri, authenticated)
                if (secret == null) error.value = T("Gebruik je hoofdwachtwoord.", "Use your master password.")
                else open(db) { secret }
            }
        })
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle(T("Ontgrendel NVict Pass", "Unlock NVict Pass"))
            .setSubtitle(subtitle())
            .setNegativeButtonText(T("Hoofdwachtwoord gebruiken", "Use master password"))
            .setAllowedAuthenticators(androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG)
            .build()
        prompt.authenticate(info, BiometricPrompt.CryptoObject(cipher))
    }

    private fun open(db: RecentDatabase, secret: suspend () -> Secret) {
        if (busy.value) return
        busy.value = true
        error.value = ""
        lifecycleScope.launch(Dispatchers.IO) {
            try {
                Session.lock.withLock {
                    val opened = Vault.open(this@AutofillActivity, Uri.parse(db.uri), secret())
                    prefs.remember(db.copy(name = opened.name))
                    withContext(Dispatchers.Main) {
                        Session.vault?.let { Session.close(this@AutofillActivity) }
                        Session.open(this@AutofillActivity, opened)
                    }
                }
            } catch (e: WrongKeyException) {
                error.value = T("Het hoofdwachtwoord of het sleutelbestand klopt niet.", "The master password or key file is not correct.")
            } catch (e: Exception) {
                error.value = e.message ?: e.javaClass.simpleName
            } finally {
                busy.value = false
            }
        }
    }

    // ------------------------------------------------------------- kiezen en invullen

    @Composable
    private fun PickPane(vault: Vault) {
        var query by remember { mutableStateOf("") }
        val all = remember(vault) { vault.entries() }
        val matches = remember(all) { Matcher.find(all, form) }
        val q = query.trim().lowercase(Locale.ROOT)
        val list = if (q.isEmpty()) matches + all.filter { it !in matches }
        else all.filter { it.title.lowercase(Locale.ROOT).contains(q) || it.username.lowercase(Locale.ROOT).contains(q) ||
            it.url.lowercase(Locale.ROOT).contains(q) }
        Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
            Spacer(Modifier.height(16.dp))
            Header(T("Kies wat je wilt invullen", "Choose what to fill in"), subtitle())
            OutlinedTextField(query, { query = it }, placeholder = { Text(T("Zoeken…", "Search…")) },
                leadingIcon = { Icon(Icons.Default.Search, null) }, singleLine = true,
                modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp))
            if (q.isEmpty() && matches.isNotEmpty()) {
                Text(T("Voor deze site of app", "For this site or app"), style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary)
            }
            LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(vertical = 6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                items(list, key = { it.uuid }) { entry ->
                    EntryRow(entry, highlighted = q.isEmpty() && entry in matches) { pick(vault, entry) }
                }
            }
            TextButton(onClick = { finish() }, modifier = Modifier.align(Alignment.End)) { Text(T("Annuleren", "Cancel")) }
        }
    }

    private fun pick(vault: Vault, entry: EntryItem) {
        val linkApp = form.webDomain.isNullOrBlank() && form.packageName.isNotBlank() && !Matcher.matches(entry, form)
        lifecycleScope.launch {
            if (linkApp) {
                // Onthouden dat dit item bij deze app hoort, zodat het de volgende keer direct in de lijst staat
                withContext(Dispatchers.IO) {
                    try { Session.lock.withLock { vault.linkApp(entry.uuid, form.packageName) } } catch (_: Exception) { }
                }
                Session.changed()
            }
            val data = Intent().putExtra(AutofillManager.EXTRA_AUTHENTICATION_RESULT,
                PassAutofillService.dataset(this@AutofillActivity, form, entry))
            setResult(RESULT_OK, data)
            finish()
        }
    }

    // ------------------------------------------------------------- opslaan

    @Composable
    private fun SavePane(vault: Vault) {
        val all = remember(vault) { vault.entries() }
        val existing = remember(all) {
            Matcher.find(all, form).filter { it.username.equals(form.username ?: "", ignoreCase = true) }
        }
        val groups = remember(vault) { vault.groups() }
        var title by remember { mutableStateOf(defaultTitle()) }
        var username by remember { mutableStateOf(form.username ?: "") }
        var password by remember { mutableStateOf(form.password ?: "") }
        var group by remember {
            mutableStateOf(prefs.autofillGroup.let { id -> groups.firstOrNull { it.uuid.toString() == id }?.uuid } ?: vault.rootUuid)
        }
        var picking by remember { mutableStateOf(false) }
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Header(T("Opslaan in NVict Pass?", "Save in NVict Pass?"), subtitle())
            existing.forEach { entry ->
                Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(T("Je hebt al een item '${entry.title}' met deze gebruikersnaam.",
                            "You already have an item '${entry.title}' with this username."))
                        Button(onClick = { update(vault, entry, password) }, enabled = !busy.value, modifier = Modifier.fillMaxWidth()) {
                            Text(T("Wachtwoord van dit item bijwerken", "Update the password of this item"))
                        }
                    }
                }
            }
            if (existing.isNotEmpty()) Text(T("Of als nieuw item:", "Or as a new item:"), color = MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedTextField(title, { title = it }, label = { Text(T("Titel", "Title")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(username, { username = it }, label = { Text(T("Gebruikersnaam", "Username")) }, singleLine = true,
                modifier = Modifier.fillMaxWidth())
            PasswordField(password, { password = it }, T("Wachtwoord", "Password"))
            val groupItem = groups.firstOrNull { it.uuid == group }
            OutlinedButton(onClick = { picking = true }, modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.Folder, null, tint = NVictColors.Purple)
                Spacer(Modifier.width(8.dp))
                Text(T("Groep: ", "Group: ") + (groupItem?.takeIf { it.parent != null }?.path ?: T("Alles (hoofdgroep)", "All (root group)")),
                    modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            ErrorLine()
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(onClick = { finish() }) { Text(T("Niet opslaan", "Don't save")) }
                Button(onClick = { add(vault, title, username, password, group) },
                    enabled = !busy.value && title.isNotBlank() && password.isNotEmpty()) { Text(T("Opslaan", "Save")) }
            }
        }
        if (picking) GroupPicker(T("Groep kiezen", "Choose group"), groups, group, onClose = { picking = false }) {
            group = it
            picking = false
        }
    }

    private fun defaultTitle(): String {
        form.webDomain?.takeIf { it.isNotBlank() }?.let { domain ->
            val main = domain.split('.').let { parts -> if (parts.size >= 2) parts[parts.size - 2] else domain }
            return main.replaceFirstChar { it.titlecase(Locale.ROOT) }
        }
        if (form.windowTitle.isNotBlank() && !form.windowTitle.contains('/')) return form.windowTitle
        return form.packageName.substringAfterLast('.').replaceFirstChar { it.titlecase(Locale.ROOT) }
    }

    private fun add(vault: Vault, title: String, username: String, password: String, group: UUID) {
        val url = form.webDomain?.takeIf { it.isNotBlank() }?.let { "https://$it" } ?: "androidapp://${form.packageName}"
        prefs.autofillGroup = group.toString()
        runSave { vault.add(group, title.trim(), username.trim(), password, url) }
    }

    private fun update(vault: Vault, entry: EntryItem, password: String) {
        runSave {
            vault.update(entry.uuid, entry.title, entry.username, password, entry.url, entry.notes, entry.fields, entry.groupUuid)
        }
    }

    private fun runSave(job: () -> Unit) {
        if (busy.value) return
        busy.value = true
        lifecycleScope.launch(Dispatchers.IO) {
            try {
                Session.lock.withLock { job() }
                withContext(Dispatchers.Main) {
                    Session.changed()
                    Toast.makeText(this@AutofillActivity, T("Opgeslagen in NVict Pass.", "Saved in NVict Pass."), Toast.LENGTH_SHORT).show()
                    finish()
                }
            } catch (e: Exception) {
                error.value = T("Opslaan is niet gelukt: ", "Saving failed: ") + (e.message ?: e.javaClass.simpleName)
            } finally {
                busy.value = false
            }
        }
    }

    // ------------------------------------------------------------- onderdelen

    private fun subtitle(): String = form.webDomain?.takeIf { it.isNotBlank() }
        ?: form.windowTitle.takeIf { it.isNotBlank() } ?: form.packageName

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
    private fun ErrorLine() {
        if (error.value.isNotEmpty()) Text(error.value, color = MaterialTheme.colorScheme.error)
    }

    @Composable
    private fun EntryRow(entry: EntryItem, highlighted: Boolean, onClick: () -> Unit) {
        Card(
            Modifier.fillMaxWidth().clickable(onClick = onClick),
            colors = CardDefaults.cardColors(
                containerColor = if (highlighted) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainer,
            ),
            shape = RoundedCornerShape(14.dp),
        ) {
            ListItem(
                colors = ListItemDefaults.colors(containerColor = Color.Transparent),
                leadingContent = { Avatar(entry.title, 38) },
                headlineContent = { Text(entry.title, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                supportingContent = {
                    Text(listOf(entry.username, hostOf(entry.url)).filter { it.isNotBlank() }.joinToString("  ·  "),
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                },
            )
        }
    }

    companion object {
        const val MODE_PICK = "pick"
        const val MODE_SAVE = "save"
        const val EXTRA_MODE = "mode"
        const val EXTRA_USERNAME_IDS = "username_ids"
        const val EXTRA_PASSWORD_IDS = "password_ids"
        const val EXTRA_DOMAIN = "domain"
        const val EXTRA_PACKAGE = "package"
        const val EXTRA_TITLE = "title"
        const val EXTRA_USERNAME = "username"
        const val EXTRA_PASSWORD = "password"

        fun intent(context: Context, mode: String, form: LoginForm): Intent =
            Intent(context, AutofillActivity::class.java)
                .putExtra(EXTRA_MODE, mode)
                .putParcelableArrayListExtra(EXTRA_USERNAME_IDS, ArrayList(form.usernameIds))
                .putParcelableArrayListExtra(EXTRA_PASSWORD_IDS, ArrayList(form.passwordIds))
                .putExtra(EXTRA_DOMAIN, form.webDomain)
                .putExtra(EXTRA_PACKAGE, form.packageName)
                .putExtra(EXTRA_TITLE, form.windowTitle)
    }
}
