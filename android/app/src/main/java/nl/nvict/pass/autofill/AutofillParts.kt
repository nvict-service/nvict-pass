package nl.nvict.pass.autofill

import android.app.assist.AssistStructure
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.text.InputType
import android.view.View
import android.view.autofill.AutofillId
import android.view.autofill.AutofillManager
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Vault
import java.util.Locale

/** Invuldienst aan- of uitzetten via de instellingen van Android. */
object AutofillSetup {
    fun isEnabled(context: Context): Boolean = try {
        context.getSystemService(AutofillManager::class.java)?.hasEnabledAutofillServices() == true
    } catch (_: Exception) {
        false
    }

    fun request(context: Context) {
        val intent = Intent(Settings.ACTION_REQUEST_SET_AUTOFILL_SERVICE)
            .setData(Uri.parse("package:${context.packageName}"))
        try {
            context.startActivity(intent)
        } catch (_: Exception) {
            try {
                context.startActivity(Intent(Settings.ACTION_SETTINGS))
            } catch (_: Exception) {
            }
        }
    }
}

/** Wat de invuldienst op een scherm heeft gevonden. */
data class LoginForm(
    val usernameIds: List<AutofillId>,
    val passwordIds: List<AutofillId>,
    /** Website (bij een browser), zonder "www.". */
    val webDomain: String?,
    val packageName: String,
    /** Titel van het venster (vaak de naam van de app), als voorstel voor de titel bij opslaan. */
    val windowTitle: String,
    val username: String?,
    val password: String?,
) {
    val allIds: List<AutofillId> get() = usernameIds + passwordIds
    val isEmpty: Boolean get() = usernameIds.isEmpty() && passwordIds.isEmpty()
}

/**
 * Zoekt gebruikersnaam- en wachtwoordvelden in een scherm van een app of website.
 * Kijkt naar de hints die apps meegeven, het type invoer, de HTML-attributen (browsers)
 * en de namen/teksten van de velden. Een tekstveld vlak vóór het wachtwoord geldt als gebruikersnaam.
 */
object FormParser {
    private enum class Kind { USERNAME, PASSWORD, OTHER, SKIP }

    private class Field(val id: AutofillId, val kind: Kind, val value: String?)

    private val USER_WORDS = listOf("user", "login", "email", "e-mail", "mail", "gebruik", "account", "identifier", "logon")
    private val PASS_WORDS = listOf("password", "passwd", "wachtwoord", "pwd", "pass", "kennwort", "mot de passe")
    private val SKIP_WORDS = listOf("search", "zoek", "otp", "code", "captcha", "pin", "verification", "2fa", "token")

    fun parse(structures: List<AssistStructure>): LoginForm? {
        if (structures.isEmpty()) return null
        val last = structures.last()
        val fields = mutableListOf<Field>()
        var webDomain: String? = null
        fun visit(node: AssistStructure.ViewNode) {
            node.webDomain?.takeIf { it.isNotBlank() }?.let { if (webDomain == null) webDomain = it }
            val id = node.autofillId
            if (id != null && node.autofillType == View.AUTOFILL_TYPE_TEXT && node.visibility == View.VISIBLE) {
                fields.add(Field(id, classify(node), node.autofillValue?.takeIf { it.isText }?.textValue?.toString()))
            }
            for (i in 0 until node.childCount) visit(node.getChildAt(i))
        }
        for (w in 0 until last.windowNodeCount) visit(last.getWindowNodeAt(w).rootViewNode)

        // Waarden van eerdere schermen (bij inloggen in twee stappen) aanvullen
        val earlier = structures.dropLast(1).flatMap { s -> (0 until s.windowNodeCount).map { s.getWindowNodeAt(it).rootViewNode } }

        val passwords = fields.filter { it.kind == Kind.PASSWORD }
        var usernames = fields.filter { it.kind == Kind.USERNAME }
        if (usernames.isEmpty() && passwords.isNotEmpty()) {
            val firstPassword = fields.indexOf(passwords.first())
            fields.subList(0, firstPassword).lastOrNull { it.kind == Kind.OTHER }?.let { usernames = listOf(it) }
        }
        if (usernames.isEmpty() && passwords.isEmpty()) return null

        var username = usernames.firstNotNullOfOrNull { it.value?.takeIf(String::isNotBlank) }
        if (username == null && earlier.isNotEmpty()) username = findEarlierUsername(earlier)
        val password = passwords.firstNotNullOfOrNull { it.value?.takeIf(String::isNotEmpty) }
        val title = (0 until last.windowNodeCount).firstNotNullOfOrNull { last.getWindowNodeAt(it).title?.toString()?.takeIf(String::isNotBlank) } ?: ""
        val pkg = last.activityComponent?.packageName ?: ""
        return LoginForm(
            usernameIds = usernames.map { it.id },
            passwordIds = passwords.map { it.id },
            webDomain = webDomain?.lowercase(Locale.ROOT)?.removePrefix("www."),
            packageName = pkg,
            windowTitle = title,
            username = username,
            password = password,
        )
    }

    private fun findEarlierUsername(roots: List<AssistStructure.ViewNode>): String? {
        var found: String? = null
        fun visit(node: AssistStructure.ViewNode) {
            if (found != null) return
            if (node.autofillType == View.AUTOFILL_TYPE_TEXT && classify(node) == Kind.USERNAME) {
                found = node.autofillValue?.takeIf { it.isText }?.textValue?.toString()?.takeIf(String::isNotBlank)
            }
            for (i in 0 until node.childCount) visit(node.getChildAt(i))
        }
        roots.forEach(::visit)
        return found
    }

    private fun classify(node: AssistStructure.ViewNode): Kind {
        val hints = node.autofillHints?.map { it.lowercase(Locale.ROOT) } ?: emptyList()
        if (hints.any { it.contains("password") }) return Kind.PASSWORD
        if (hints.any { it.contains("username") || it.contains("email") || it == View.AUTOFILL_HINT_PHONE.lowercase(Locale.ROOT) }) {
            return Kind.USERNAME
        }
        if (hints.any { it.contains("otp") || it.contains("sms") || it.contains("creditcard") || it.contains("postal") }) return Kind.SKIP

        val html = node.htmlInfo
        if (html != null) {
            if (!html.tag.equals("input", ignoreCase = true)) return Kind.SKIP
            val attrs = html.attributes?.associate { (it.first ?: "").lowercase(Locale.ROOT) to (it.second ?: "").lowercase(Locale.ROOT) } ?: emptyMap()
            when (attrs["type"]) {
                "password" -> return Kind.PASSWORD
                "email" -> return Kind.USERNAME
                "hidden", "checkbox", "radio", "submit", "button", "search", "number", "date", "file" -> return Kind.SKIP
            }
            val ac = attrs["autocomplete"] ?: ""
            if (ac.contains("password")) return Kind.PASSWORD
            if (ac.contains("username") || ac.contains("email")) return Kind.USERNAME
            if (ac.contains("one-time-code")) return Kind.SKIP
            val names = listOf(attrs["name"], attrs["id"], attrs["placeholder"], attrs["aria-label"]).joinToString(" ") { it ?: "" }
            return byWords(names)
        }

        val type = node.inputType
        val cls = type and InputType.TYPE_MASK_CLASS
        val variation = type and InputType.TYPE_MASK_VARIATION
        if (cls == InputType.TYPE_CLASS_TEXT) {
            if (variation == InputType.TYPE_TEXT_VARIATION_PASSWORD || variation == InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD ||
                variation == InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD) return Kind.PASSWORD
            if (variation == InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS || variation == InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS) {
                return Kind.USERNAME
            }
        }
        if (cls == InputType.TYPE_CLASS_NUMBER && variation == InputType.TYPE_NUMBER_VARIATION_PASSWORD) return Kind.PASSWORD
        if (type == 0 && node.className?.contains("EditText") != true) return Kind.SKIP
        val names = listOf(node.idEntry, node.hint, node.contentDescription?.toString()).joinToString(" ") { it ?: "" }
        return byWords(names)
    }

    private fun byWords(text: String): Kind {
        val t = text.lowercase(Locale.ROOT)
        return when {
            SKIP_WORDS.any { t.contains(it) } -> Kind.SKIP
            PASS_WORDS.any { t.contains(it) } -> Kind.PASSWORD
            USER_WORDS.any { t.contains(it) } -> Kind.USERNAME
            else -> Kind.OTHER
        }
    }
}

/** Welke items horen bij een website of app. */
object Matcher {
    fun matches(entry: EntryItem, form: LoginForm): Boolean {
        val domain = form.webDomain
        if (!domain.isNullOrBlank()) {
            val urls = listOf(entry.url) + entry.fields.filter { it.name.startsWith("KP2A_URL") || it.name.startsWith("URL") }.map { it.value }
            return urls.any { sameSite(hostOf(it), domain) }
        }
        val pkg = form.packageName
        if (pkg.isBlank()) return false
        if (entry.url.equals("androidapp://$pkg", ignoreCase = true)) return true
        return entry.fields.any { (it.name == Vault.APP_FIELD || it.name.startsWith("${Vault.APP_FIELD}_")) && it.value == pkg }
    }

    fun find(entries: List<EntryItem>, form: LoginForm): List<EntryItem> = entries.filter { matches(it, form) }

    private fun hostOf(url: String): String {
        if (url.isBlank() || url.startsWith("androidapp://")) return ""
        val full = if (url.contains("://")) url else "https://$url"
        return (Uri.parse(full).host ?: "").lowercase(Locale.ROOT).removePrefix("www.")
    }

    /** Zelfde site: gelijk, of de een is een subdomein van de ander (login.bank.nl en bank.nl). */
    private fun sameSite(entryHost: String, domain: String): Boolean {
        if (entryHost.isBlank()) return false
        return entryHost == domain || domain.endsWith(".$entryHost") || entryHost.endsWith(".$domain")
    }
}
