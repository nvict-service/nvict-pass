package nl.nvict.pass.passkey

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings

/** Opent het scherm van Android waar je NVict Pass als dienst voor passkeys aanzet (Android 14 en nieuwer). */
object PasskeySetup {
    fun open(context: Context) {
        val tries = listOf(
            Intent(Settings.ACTION_CREDENTIAL_PROVIDER).setData(Uri.parse("package:${context.packageName}")),
            Intent(Settings.ACTION_CREDENTIAL_PROVIDER),
            Intent(Settings.ACTION_SETTINGS),
        )
        for (intent in tries) {
            try {
                context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                return
            } catch (_: Exception) {
                // volgende proberen
            }
        }
    }
}
