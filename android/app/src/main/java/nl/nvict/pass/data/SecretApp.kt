package nl.nvict.pass.data

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import java.security.MessageDigest

/**
 * Gegevens van een item doorgeven aan de app NVict Secret op hetzelfde toestel, die er een eenmalige link van maakt. Die app is
 * voor eigen gebruik; staat hij er niet, dan is hier niets van te zien. NVict Pass heeft zelf geen internettoestemming.
 */
object SecretApp {
    private const val PACKAGE = "nl.nvict.secret"
    private const val MAX_CHARS = 20_000

    /** Ondertekening van NVict Secret: een andere app met dezelfde pakketnaam krijgt niets. */
    private const val CERTIFICATE = "792F82DA545C074AA012D8466A21FA47212A0EBF05DB4CB8CA55A93D7D4AA529"

    fun installed(context: Context): Boolean = try {
        certificates(context.packageManager).map { cert ->
            MessageDigest.getInstance("SHA-256").digest(cert).joinToString("") { "%02X".format(it) }
        } == listOf(CERTIFICATE)
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    @Suppress("DEPRECATION")
    private fun certificates(pm: PackageManager): List<ByteArray> =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            pm.getPackageInfo(PACKAGE, PackageManager.GET_SIGNING_CERTIFICATES).signingInfo?.apkContentsSigners?.map { it.toByteArray() }.orEmpty()
        } else {
            pm.getPackageInfo(PACKAGE, PackageManager.GET_SIGNATURES).signatures?.map { it.toByteArray() }.orEmpty()
        }

    fun fits(items: List<Pair<String, String>>): Boolean =
        items.isNotEmpty() && items.sumOf { it.first.length + it.second.length } <= MAX_CHARS

    /** Opent NVict Secret met de gekozen velden; false als dat niet lukt. */
    fun send(context: Context, title: String, items: List<Pair<String, String>>, code: String): Boolean {
        val activity = generateSequence(context) { (it as? ContextWrapper)?.baseContext }.filterIsInstance<Activity>().firstOrNull()
        if (activity == null || !installed(context)) return false
        val intent = Intent("$PACKAGE.action.SHARE").setClassName(PACKAGE, "$PACKAGE.PassActivity")
            .putExtra("title", title).putExtra("code", code)
            .putExtra("names", items.map { it.first }.toTypedArray()).putExtra("values", items.map { it.second }.toTypedArray())
        return try {
            // "ForResult" omdat Android dan aan NVict Secret meldt dat NVict Pass de aanroeper is; er komt niets terug
            @Suppress("DEPRECATION")
            activity.startActivityForResult(intent, 0)
            true
        } catch (_: ActivityNotFoundException) {
            false
        } catch (_: SecurityException) {
            false
        }
    }
}
