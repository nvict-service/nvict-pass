package nl.nvict.pass.data

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import org.json.JSONObject
import java.util.Locale

/**
 * Vertrouwde browsers: pakketnaam én ondertekening moeten in de lijsten in assets/ staan (dezelfde lijsten als voor
 * passkeys). Alleen van zo'n browser gelooft de invuldienst het webadres. Elke andere app kan een webadres
 * voorwenden om inloggegevens van een andere site te krijgen; daar telt dus alleen de app zelf.
 */
object Browsers {
    val LISTS = listOf("passkeys_privileged_apps_google.json", "passkeys_privileged_apps_community.json")
    @Volatile private var known: Map<String, Set<String>>? = null

    /** Pakketnaam → vingerafdrukken (SHA-256, hex zonder dubbele punten) uit de lijsten. */
    fun parse(lists: List<String>): Map<String, Set<String>> {
        val out = HashMap<String, MutableSet<String>>()
        for (text in lists) {
            val apps = try { JSONObject(text).optJSONArray("apps") } catch (_: Exception) { null } ?: continue
            for (i in 0 until apps.length()) {
                val app = apps.optJSONObject(i) ?: continue
                if (app.optString("type") != "android") continue
                val info = app.optJSONObject("info") ?: continue
                val name = info.optString("package_name")
                val signatures = info.optJSONArray("signatures") ?: continue
                for (j in 0 until signatures.length()) {
                    val print = signatures.optJSONObject(j)?.optString("cert_fingerprint_sha256").orEmpty()
                        .replace(":", "").lowercase(Locale.ROOT)
                    if (name.isNotEmpty() && print.length == 64) out.getOrPut(name) { HashSet() }.add(print)
                }
            }
        }
        return out
    }

    private fun known(context: Context): Map<String, Set<String>> = known ?: parse(LISTS.mapNotNull { name ->
        try { context.assets.open(name).bufferedReader().use { it.readText() } } catch (_: Exception) { null }
    }).also { known = it }

    fun isTrusted(context: Context, packageName: String): Boolean {
        val prints = known(context)[packageName] ?: return false
        return try {
            signers(context, packageName).any { Vault.sha256(it) in prints }
        } catch (_: Exception) {
            false
        }
    }

    @Suppress("DEPRECATION")
    private fun signers(context: Context, packageName: String): List<ByteArray> {
        val pm = context.packageManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            val info = pm.getPackageInfo(packageName, PackageManager.GET_SIGNING_CERTIFICATES).signingInfo ?: return emptyList()
            val list = if (info.hasMultipleSigners()) info.apkContentsSigners else info.signingCertificateHistory
            return list?.map { it.toByteArray() } ?: emptyList()
        }
        return pm.getPackageInfo(packageName, PackageManager.GET_SIGNATURES).signatures?.map { it.toByteArray() } ?: emptyList()
    }
}
