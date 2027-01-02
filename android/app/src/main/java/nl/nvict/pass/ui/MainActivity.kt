package nl.nvict.pass.ui

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PersistableBundle
import android.view.WindowManager
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import nl.nvict.pass.data.T
import javax.crypto.Cipher

class MainActivity : FragmentActivity() {
    private val viewModel: MainViewModel by viewModels()
    private val handler = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Geen schermafbeeldingen en geen voorbeeld in de lijst met recente apps (tenzij toegestaan in Instellingen)
        followScreenCapture()
        enableEdgeToEdge()
        viewModel.biometricPrompt = ::showBiometric
        setContent {
            NVictTheme {
                App(viewModel, onCopy = ::copySecret)
            }
        }
    }

    override fun onStart() {
        super.onStart()
        viewModel.onForeground()
    }

    override fun onDestroy() {
        if (viewModel.biometricPrompt != null) viewModel.biometricPrompt = null
        super.onDestroy()
    }

    private fun showBiometric(cipher: Cipher, title: String, onSuccess: (Cipher) -> Unit) {
        val prompt = BiometricPrompt(
            this,
            ContextCompat.getMainExecutor(this),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    result.cryptoObject?.cipher?.let(onSuccess)
                }
            },
        )
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle(title)
            .setSubtitle(T("Gebruik je vingerafdruk of gezicht", "Use your fingerprint or face"))
            .setNegativeButtonText(T("Hoofdwachtwoord gebruiken", "Use master password"))
            .setAllowedAuthenticators(androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG)
            .build()
        prompt.authenticate(info, BiometricPrompt.CryptoObject(cipher))
    }

    /** Kopiëren als gevoelige inhoud (niet zichtbaar in de klembordmelding) en na X seconden wissen. */
    private fun copySecret(text: String, label: String): Int {
        val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        val clip = ClipData.newPlainText(label, text)
        clip.description.extras = PersistableBundle().apply {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true)
            } else {
                putBoolean("android.content.extra.IS_SENSITIVE", true)
            }
        }
        clipboard.setPrimaryClip(clip)
        val seconds = viewModel.prefs.clipboardSeconds
        if (seconds > 0) {
            handler.postDelayed({
                // Op de achtergrond mag een app het klembord niet lezen (Android 10+): dan toch wissen
                val current = try { clipboard.primaryClip?.getItemAt(0)?.text?.toString() } catch (_: Exception) { null }
                if (current == null || current == text) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) clipboard.clearPrimaryClip()
                    else clipboard.setPrimaryClip(ClipData.newPlainText("", ""))
                }
            }, seconds * 1000L)
        }
        return seconds
    }
}
