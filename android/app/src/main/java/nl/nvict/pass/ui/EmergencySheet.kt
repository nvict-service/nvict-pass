package nl.nvict.pass.ui

import android.app.Activity
import android.content.Context
import android.print.PrintAttributes
import android.print.PrintManager
import android.text.Html
import android.webkit.WebView
import android.webkit.WebViewClient
import nl.nvict.pass.data.Keyfile
import nl.nvict.pass.data.T
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Noodblad, gelijk aan dat van de Windows-versie: het wachtwoord schrijft de gebruiker zelf op. */
object EmergencySheet {
    private var printingView: WebView? = null

    private fun esc(text: String): String = Html.escapeHtml(text)

    fun html(dbName: String, location: String, keyfileName: String?, key: ByteArray?): String {
        val today = SimpleDateFormat("dd-MM-yyyy", Locale.ROOT).format(Date())
        val keyBlock = when {
            key != null -> {
                val groups = Keyfile.recoveryGroups(key)
                val rows = groups.chunked(4).joinToString("") { row ->
                    "<tr>" + row.joinToString("") { "<td class='code'>$it</td>" } + "</tr>"
                }
                """
                <h2>${T("Sleutelbestand", "Key file")}</h2>
                <p>${T("Deze database heeft ook een sleutelbestand nodig:", "This database also needs a key file:")} <b>${esc(keyfileName ?: "")}</b></p>
                <p>${T("Sleutelbestand kwijt? Kies bij het ontgrendelen <i>Herstel met de code van je noodblad</i> en typ deze code over:",
                    "Lost the key file? When unlocking, choose <i>Restore with the code from your emergency sheet</i> and type this code:")}</p>
                <table class='codes'>$rows</table>
                <p>${T("Controlegetal:", "Checksum:")} <span class='code'>${Keyfile.checksum(key)}</span></p>
                """
            }
            keyfileName != null -> """
                <h2>${T("Sleutelbestand", "Key file")}</h2>
                <p>${T("Deze database heeft ook dit sleutelbestand nodig. Bewaar er een kopie van:", "This database also needs this key file. Keep a copy of it:")} <b>${esc(keyfileName)}</b></p>
                """
            else -> ""
        }
        return """
        <html><head><meta charset='utf-8'><style>
          body { font-family: sans-serif; font-size: 11pt; color: #1c1c1c; margin: 24px; }
          h1 { font-size: 22pt; color: #10a2dd; margin-bottom: 0; }
          h2 { font-size: 13pt; margin: 18px 0 4px 0; }
          .muted { color: #555; }
          .warn { border: 2px solid #d13438; padding: 10px; }
          .box { border: 1.5px solid #1c1c1c; height: 48px; margin: 8px 0; }
          .code { font-family: monospace; font-size: 14pt; letter-spacing: 1px; }
          table.codes td { border: 1px solid #999; padding: 6px 10px; }
          table.codes { border-collapse: collapse; }
        </style></head><body>
        <h1>NVict Pass &mdash; ${T("Noodblad", "Emergency sheet")}</h1>
        <p class='muted'>${T("Gemaakt op", "Created on")} $today</p>
        <div class='warn'><b>${T("Bewaar dit blad op een veilige plek", "Keep this sheet in a safe place")}</b>,
          ${T("bijvoorbeeld in een kluis of bij je belangrijke papieren. Wie dit blad heeft, kan bij al je wachtwoorden. Zonder hoofdwachtwoord kan niemand je gegevens terughalen, ook NVict niet.",
              "for example in a safe or with your important papers. Anyone who has this sheet can access all your passwords. Without the master password nobody can recover your data, not even NVict.")}</div>
        <h2>${T("Database", "Database")}</h2>
        <p>${T("Naam:", "Name:")} <b>${esc(dbName)}</b><br>${T("Bestand:", "File:")} <b>${esc(location)}</b></p>
        <h2>${T("Hoofdwachtwoord", "Master password")}</h2>
        <p>${T("Schrijf hieronder je hoofdwachtwoord, duidelijk leesbaar. Let op hoofdletters, kleine letters en tekens.",
            "Write your master password below, clearly legible. Mind upper case, lower case and symbols.")}</p>
        <div class='box'></div><div class='box'></div>
        $keyBlock
        <h2>${T("Telefoon of pc kwijt of kapot?", "Lost or broken phone or PC?")}</h2>
        <ol>
          <li>${T("Installeer NVict Pass (Google Play, Microsoft Store of www.nvict.nl).", "Install NVict Pass (Google Play, Microsoft Store or www.nvict.nl).")}</li>
          <li>${T("Open het databasebestand uit je cloud (OneDrive, Google Drive, Dropbox, ...).", "Open the database file from your cloud (OneDrive, Google Drive, Dropbox, ...).")}</li>
          <li>${T("Ontgrendel met het hoofdwachtwoord van dit blad.", "Unlock with the master password from this sheet.")}</li>
        </ol>
        <p class='muted'>NVict Pass &middot; www.nvict.nl</p>
        </body></html>
        """.trimIndent()
    }

    fun print(activity: Activity, html: String) {
        val webView = WebView(activity)
        webView.settings.javaScriptEnabled = false
        webView.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView, url: String?) {
                val manager = activity.getSystemService(Context.PRINT_SERVICE) as PrintManager
                val name = "NVict Pass - " + T("noodblad", "emergency sheet")
                manager.print(
                    name,
                    view.createPrintDocumentAdapter(name),
                    PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build(),
                )
                printingView = null
            }
        }
        webView.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
        printingView = webView // vasthouden tot het afdrukken is gestart
    }
}
