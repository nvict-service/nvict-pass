package nl.nvict.pass.data

import java.util.Locale

/**
 * Importeren uit CSV-bestanden van Chrome, Edge, Firefox, Bitwarden, KeePassXC en andere, en exporteren naar CSV
 * (kolommen van KeePassXC). Dezelfde regels als `nvict_pass/core/transfer.py`.
 */
object Transfer {
    val EXPORT_HEADER = listOf("Group", "Title", "Username", "Password", "URL", "Notes", "TOTP", "Icon", "Last Modified", "Created")

    data class Record(
        val title: String = "",
        val username: String = "",
        val password: String = "",
        val url: String = "",
        val notes: String = "",
        /** Pad van de groep, delen gescheiden door "/" (leeg = in de importgroep zelf). */
        val group: String = "",
        val favorite: Boolean = false,
        val tags: List<String> = emptyList(),
    )

    data class ParseResult(val source: String, val records: List<Record>)

    class ImportException(message: String) : Exception(message)

    private fun norm(name: String) = name.trim().lowercase(Locale.ROOT).filter { it.isLetterOrDigit() }

    /** Kiest het scheidingsteken (komma, puntkomma of tab) dat het vaakst in de kopregel staat, buiten aanhalingstekens. */
    private fun delimiter(text: String): Char {
        val counts = mutableMapOf(',' to 0, ';' to 0, '\t' to 0)
        var quoted = false
        for (c in text) {
            if (c == '"') quoted = !quoted
            if (!quoted && (c == '\n' || c == '\r')) break
            if (!quoted && c in counts) counts[c] = counts.getValue(c) + 1
        }
        return counts.maxByOrNull { it.value }?.takeIf { it.value > 0 }?.key ?: ','
    }

    /** CSV volgens RFC 4180: velden tussen aanhalingstekens mogen scheidingstekens, regeleinden en "" bevatten. */
    fun readCsv(text: String): List<List<String>> {
        val sep = delimiter(text)
        val rows = mutableListOf<List<String>>()
        var row = mutableListOf<String>()
        val field = StringBuilder()
        var quoted = false
        var i = 0
        while (i < text.length) {
            val c = text[i]
            when {
                quoted && c == '"' && i + 1 < text.length && text[i + 1] == '"' -> { field.append('"'); i++ }
                c == '"' && (quoted || field.isEmpty()) -> quoted = !quoted
                !quoted && c == sep -> { row.add(field.toString()); field.setLength(0) }
                !quoted && (c == '\n' || c == '\r') -> {
                    if (c == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++
                    row.add(field.toString()); field.setLength(0)
                    rows.add(row); row = mutableListOf()
                }
                else -> field.append(c)
            }
            i++
        }
        if (field.isNotEmpty() || row.isNotEmpty()) { row.add(field.toString()); rows.add(row) }
        return rows
    }

    private fun titleFromUrl(url: String): String {
        val host = url.substringAfter("://").substringBefore('/').substringAfterLast('@').substringBefore(':')
        return host.removePrefix("www.")
    }

    fun parseCsv(raw: String): ParseResult {
        val text = raw.removePrefix("\uFEFF")
        if (text.isBlank()) throw ImportException(T("Het bestand is leeg.", "The file is empty."))
        val rows = readCsv(text)
        val header = rows.first().map(::norm)
        val data = rows.drop(1).filter { r -> r.any { it.isNotBlank() } }.map { r -> header.zip(r).toMap() }
        val cols = header.toSet()
        fun Map<String, String>.v(vararg names: String): String = names.firstNotNullOfOrNull { this[it]?.trim()?.takeIf(String::isNotEmpty) } ?: ""
        fun Map<String, String>.raw(name: String): String = this[name] ?: ""

        val (source, records) = when {
            cols.containsAll(listOf("loginpassword", "name")) -> "Bitwarden" to data.mapNotNull { row ->
                val kind = row.v("type").ifEmpty { "login" }.lowercase(Locale.ROOT)
                if (kind != "login" && kind != "note") return@mapNotNull null
                val extra = row.v("fields")
                Record(
                    title = row.v("name"), username = row.v("loginusername"), password = row.raw("loginpassword"),
                    url = row.v("loginuri").substringBefore(',').trim(),
                    notes = listOf(row.raw("notes"), extra).filter { it.isNotBlank() }.joinToString("\n\n"),
                    group = row.v("folder"), favorite = row.v("favorite") in setOf("1", "true", "yes"),
                )
            }
            cols.containsAll(listOf("title", "username", "password", "group")) -> "KeePassXC" to data.map { row ->
                val parts = row.v("group").split('/').filter { it.isNotEmpty() }
                Record(row.v("title"), row.v("username"), row.raw("password"), row.v("url"), row.raw("notes"),
                    parts.drop(1).joinToString("/"))
            }
            cols.containsAll(listOf("url", "username", "password", "httprealm")) -> "Firefox" to data.map { row ->
                Record(titleFromUrl(row.v("url")), row.v("username"), row.raw("password"), row.v("url"))
            }
            cols.containsAll(listOf("name", "url", "username", "password")) -> "Chrome / Edge" to data.map { row ->
                Record(row.v("name").ifEmpty { titleFromUrl(row.v("url")) }, row.v("username"), row.raw("password"),
                    row.v("url"), row.v("note", "notes"))
            }
            else -> {
                val titleCol = listOf("title", "name", "titel", "naam", "account").firstOrNull { it in cols }
                val userCol = listOf("username", "user", "login", "email", "gebruikersnaam", "loginname").firstOrNull { it in cols }
                val passCol = listOf("password", "pass", "wachtwoord").firstOrNull { it in cols }
                val urlCol = listOf("url", "website", "uri", "loginuri", "site", "web").firstOrNull { it in cols }
                val notesCol = listOf("notes", "note", "notities", "notitie", "extra", "comments").firstOrNull { it in cols }
                if (passCol == null || (titleCol == null && urlCol == null && userCol == null)) {
                    throw ImportException(T(
                        "Dit CSV-bestand wordt niet herkend: er moet minstens een kolom voor het wachtwoord en een voor de naam, website of gebruikersnaam in staan.",
                        "This CSV file is not recognised: it needs at least a column for the password and one for the name, website or username."))
                }
                "CSV" to data.map { row ->
                    val url = urlCol?.let { row.v(it) } ?: ""
                    Record(
                        title = (titleCol?.let { row.v(it) } ?: "").ifEmpty { titleFromUrl(url) },
                        username = userCol?.let { row.v(it) } ?: "", password = row.raw(passCol), url = url,
                        notes = notesCol?.let { row.raw(it) } ?: "",
                    )
                }
            }
        }
        return ParseResult(source, records.filter { it.title.isNotEmpty() || it.username.isNotEmpty() || it.password.isNotEmpty() || it.url.isNotEmpty() })
    }

    fun exportCsv(rows: List<List<String>>): String {
        fun quote(v: String) = "\"" + v.replace("\"", "\"\"") + "\""
        return (listOf(EXPORT_HEADER) + rows).joinToString("") { r -> r.joinToString(",") { quote(it) } + "\r\n" }
    }
}
