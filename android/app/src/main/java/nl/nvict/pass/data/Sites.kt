package nl.nvict.pass.data

import java.util.Locale

/**
 * Hoort een opgeslagen adres bij de site die om inloggegevens vraagt? Zelfde regels als `nvict_pass/core/sites.py`.
 * Gelijk domein, of de een is een subdomein van de ander (login.bank.nl en bank.nl). Het gedeelde stuk moet wel een
 * eigen domein zijn: "co.uk" of een gedeelde dienst als "github.io" telt niet, anders zou iemand.github.io de
 * gegevens van een-ander.github.io krijgen. De lijsten zijn een selectie, niet de volledige Public Suffix List.
 */
object Sites {
    /** Landdomeinen met een vast tweede deel (voorbeeld.co.uk). */
    val SECOND_LEVEL = setOf(
        "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "ltd.uk", "plc.uk", "net.uk",
        "sch.uk", "com.au", "net.au", "org.au", "edu.au", "gov.au", "co.nz", "net.nz",
        "org.nz", "co.za", "com.br", "com.mx", "com.ar", "com.tr", "com.cn", "net.cn",
        "org.cn", "com.hk", "com.sg", "com.tw", "co.jp", "ne.jp", "or.jp", "co.kr",
        "co.in", "net.in", "org.in", "co.il", "com.pl", "com.ua", "co.at", "or.at",
        "com.pt", "com.gr", "com.ru", "co.id", "com.my", "com.ph", "com.vn", "co.th",
        "com.eg", "com.sa", "com.ng", "co.ke",
    )

    /** Diensten waar elke klant een eigen subdomein heeft. */
    val SHARED = setOf(
        "github.io", "gitlab.io", "github.dev", "pages.dev", "workers.dev", "web.app",
        "firebaseapp.com", "appspot.com", "googleusercontent.com", "netlify.app", "vercel.app", "herokuapp.com",
        "onrender.com", "fly.dev", "glitch.me", "repl.co", "replit.app", "azurewebsites.net",
        "azurestaticapps.net", "cloudfront.net", "amazonaws.com", "sharepoint.com", "onmicrosoft.com", "blogspot.com",
        "blogspot.nl", "wordpress.com", "wixsite.com", "weebly.com", "ngrok.io", "ngrok-free.app",
        "synology.me", "myds.me", "quickconnect.to", "myqnapcloud.com", "duckdns.org", "ddns.net",
        "no-ip.org", "mooo.com",
    )

    /** Het domein uit een adres, kleine letters, zonder "www."; leeg als er geen is. */
    fun hostOf(url: String): String {
        if (url.isBlank() || url.startsWith("androidapp://")) return ""
        val rest = url.substringAfter("://").substringBefore('/').substringBefore('?').substringBefore('#').substringAfterLast('@')
        val host = (if (rest.startsWith("[")) rest.substringBefore(']') + "]" else rest.substringBefore(':'))
            .lowercase(Locale.ROOT).trimEnd('.')
        return host.removePrefix("www.")
    }

    private fun isIp(host: String) = ':' in host || host.split('.').all { part -> part.isNotEmpty() && part.all(Char::isDigit) }

    /** Mag [parent] gelden als gezamenlijk domein voor zijn subdomeinen? */
    fun canShare(parent: String): Boolean =
        '.' in parent && !isIp(parent) && parent !in SHARED && parent !in SECOND_LEVEL

    fun sameSite(entryHost: String, site: String): Boolean {
        if (entryHost.isBlank() || site.isBlank()) return false
        if (entryHost == site) return true
        if (site.endsWith(".$entryHost")) return canShare(entryHost)
        if (entryHost.endsWith(".$site")) return canShare(site)
        return false
    }
}
