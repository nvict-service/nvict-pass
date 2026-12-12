package nl.nvict.pass.ui

import android.net.Uri
import androidx.biometric.BiometricPrompt
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Storage
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import nl.nvict.pass.data.Prefs
import nl.nvict.pass.data.RecentDatabase
import nl.nvict.pass.data.Secret
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.Storage
import nl.nvict.pass.data.T
import nl.nvict.pass.data.Vault
import nl.nvict.pass.data.WrongKeyException
import nl.nvict.pass.security.BiometricVault

/**
 * Ontgrendelen buiten de app (invullen, passkeys): kies de database, vingerafdruk of hoofdwachtwoord.
 * Opent de database in de gedeelde [Session], zodat de app en de diensten dezelfde geopende database gebruiken.
 * Het ingevulde hoofdwachtwoord wordt na elke poging gewist.
 */
class QuickUnlock(
    private val activity: FragmentActivity,
    private val prefs: Prefs,
    private val busy: MutableState<Boolean>,
    private val error: MutableState<String>,
    private val subtitle: () -> String,
) {
    @Composable
    fun Pane(title: String = T("Ontgrendel NVict Pass", "Unlock NVict Pass"), onCancel: () -> Unit) {
        val recent = remember { prefs.recent() }
        var chosen by remember { mutableStateOf(recent.firstOrNull()) }
        var password by remember { mutableStateOf("") }
        var menu by remember { mutableStateOf(false) }
        val db = chosen
        val biometric = db != null && BiometricVault.available(activity) &&
            BiometricVault.status(activity, db.uri, prefs.biometricDays) == BiometricVault.Status.VALID
        LaunchedEffect(db?.uri) { if (biometric && db != null) unlockWithBiometric(db) }

        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                Logo(40)
                Spacer(Modifier.width(12.dp))
                Column {
                    Text(title, style = MaterialTheme.typography.titleLarge)
                    val sub = subtitle()
                    if (sub.isNotBlank()) Text(sub, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2,
                        overflow = TextOverflow.Ellipsis)
                }
            }
            if (db == null) {
                Text(T("Open NVict Pass eerst één keer en kies je database.", "Open NVict Pass once first and choose your database."))
                Button(onClick = onCancel) { Text(T("Sluiten", "Close")) }
                return@Column
            }
            Box {
                OutlinedButton(onClick = { menu = true }, enabled = recent.size > 1, modifier = Modifier.fillMaxWidth()) {
                    Text(db.name.ifBlank { T("Database", "Database") }, modifier = Modifier.weight(1f), maxLines = 1,
                        overflow = TextOverflow.Ellipsis)
                }
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    recent.sortedByDescending { it.favorite }.forEach { item ->
                        DropdownMenuItem(text = { Text(item.name.ifBlank { "Database" }) },
                            leadingIcon = { Icon(if (item.favorite) Icons.Default.Star else Icons.Default.Storage, null) },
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
                onDone = { unlockWithPassword(db, password); password = "" })
            if (error.value.isNotEmpty()) Text(error.value, color = MaterialTheme.colorScheme.error)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(onClick = onCancel) { Text(T("Annuleren", "Cancel")) }
                Button(onClick = { unlockWithPassword(db, password); password = "" }, enabled = !busy.value) {
                    Text(T("Ontgrendelen", "Unlock"))
                }
            }
        }
    }

    private fun unlockWithPassword(db: RecentDatabase, password: String) {
        if (password.isEmpty() && db.keyfileUri.isEmpty()) {
            error.value = T("Vul je hoofdwachtwoord in.", "Enter your master password.")
            return
        }
        open(db) {
            val keyfile = if (db.keyfileUri.isNotEmpty()) Storage.read(activity, Uri.parse(db.keyfileUri)) else null
            Secret(password, keyfile)
        }
    }

    private fun unlockWithBiometric(db: RecentDatabase) {
        val cipher = BiometricVault.decryptCipher(activity, db.uri) ?: run {
            error.value = T("Gebruik je hoofdwachtwoord.", "Use your master password.")
            return
        }
        val prompt = BiometricPrompt(activity, ContextCompat.getMainExecutor(activity), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                val authenticated = result.cryptoObject?.cipher ?: return
                val secret = BiometricVault.load(activity, db.uri, authenticated)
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
        activity.lifecycleScope.launch(Dispatchers.IO) {
            try {
                Session.lock.withLock {
                    val opened = Vault.open(activity, Uri.parse(db.uri), secret())
                    prefs.remember(db.copy(name = opened.name))
                    withContext(Dispatchers.Main) {
                        Session.vault?.let { Session.close(activity) }
                        Session.open(activity, opened)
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
}
