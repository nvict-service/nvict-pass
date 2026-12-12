package nl.nvict.pass.passkey

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.credentials.provider.CallingAppInfo
import nl.nvict.pass.data.Passkeys
import nl.nvict.pass.data.T

/**
 * Wie vraagt om een passkey? Een vertrouwde browser (Chrome, Firefox, Edge, Samsung Internet …, uit de lijsten in
 * assets/) geeft de origin van de website door; een gewone app heeft als origin de vingerafdruk van haar
 * ondertekening. Bij een app kan NVict Pass zonder internet niet nagaan of de app bij de website hoort: daarom
 * vraagt het scherm dan eerst om bevestiging (en onthoudt het die per item).
 */
@RequiresApi(Build.VERSION_CODES.UPSIDE_DOWN_CAKE)
class Caller(
    /** https://… (browser) of android:apk-key-hash:… (app). */
    val origin: String,
    /** Domein van de website bij een browser; null bij een app. */
    val webHost: String?,
    val packageName: String,
    /** "pakket|sha256 van het certificaat" om een app per passkey te onthouden. */
    val appId: String,
    val label: String,
) {
    val isBrowser: Boolean get() = webHost != null

    companion object {
        private val LISTS = listOf("passkeys_privileged_apps_google.json", "passkeys_privileged_apps_community.json")
        @Volatile private var lists: List<String>? = null

        private fun lists(context: Context): List<String> = lists ?: LISTS.mapNotNull { name ->
            try { context.assets.open(name).bufferedReader().use { it.readText() } } catch (_: Exception) { null }
        }.also { lists = it }

        fun resolve(context: Context, info: CallingAppInfo): Caller {
            val web = lists(context).firstNotNullOfOrNull { list ->
                try { info.getOrigin(list)?.removeSuffix("/") } catch (_: Exception) { null }
            }
            val signing = info.signingInfo
            val cert = if (signing.hasMultipleSigners()) signing.apkContentsSigners.firstOrNull()
            else signing.signingCertificateHistory?.firstOrNull() ?: signing.apkContentsSigners.firstOrNull()
            val hash = cert?.let { Passkeys.sha256(it.toByteArray()) } ?: ByteArray(0)
            val appId = info.packageName + "|" + hash.joinToString("") { "%02x".format(it) }
            val label = try {
                val pm = context.packageManager
                pm.getApplicationLabel(pm.getApplicationInfo(info.packageName, 0)).toString()
            } catch (_: Exception) {
                info.packageName
            }
            if (web != null) {
                return Caller(web, Passkeys.effectiveDomain(web), info.packageName, appId, label)
            }
            if (isBrowser(context, info.packageName)) {
                throw Passkeys.PasskeyException(T(
                    "$label staat niet in de lijst met vertrouwde browsers voor passkeys.",
                    "$label is not in the list of trusted browsers for passkeys."))
            }
            if (hash.isEmpty()) throw Passkeys.PasskeyException(T("Onbekende app.", "Unknown app."))
            return Caller("android:apk-key-hash:" + Passkeys.b64url(hash), null, info.packageName, appId, label)
        }

        private fun isBrowser(context: Context, packageName: String): Boolean = try {
            val intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://www.example.com")).addCategory(Intent.CATEGORY_BROWSABLE)
            context.packageManager.queryIntentActivities(intent, PackageManager.ResolveInfoFlags.of(PackageManager.MATCH_ALL.toLong()))
                .any { it.activityInfo.packageName == packageName }
        } catch (_: Exception) {
            false
        }
    }
}
