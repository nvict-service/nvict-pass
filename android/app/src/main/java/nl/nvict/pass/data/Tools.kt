package nl.nvict.pass.data

import app.keemobile.kotpass.database.Credentials
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Locale

/** Tekst in de taal van de telefoon: Nederlands of anders Engels. */
fun T(nl: String, en: String): String = if (Locale.getDefault().language == "nl") nl else en

/** Sleutelbestand in het KeePass 2.0-formaat, met herstelcode voor het noodblad. */
object Keyfile {
    private val random = SecureRandom()

    fun generateKey(): ByteArray = ByteArray(32).also(random::nextBytes)

    fun xml(key: ByteArray): ByteArray = Credentials.createKeyfile(key).toByteArray(Charsets.UTF_8)

    fun checksum(key: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(key).take(4).joinToString("") { "%02X".format(it) }

    fun recoveryGroups(key: ByteArray): List<String> =
        key.joinToString("") { "%02X".format(it) }.chunked(4)

    /** De sleutel uit een KeePass 2.0-sleutelbestand, of null bij een ander soort bestand. */
    fun keyFromXml(data: ByteArray): ByteArray? {
        val text = data.toString(Charsets.UTF_8)
        if (!text.contains("<KeyFile>") || !text.contains("<Version>2.0</Version>")) return null
        val match = Regex("""<Data\s+Hash="([0-9A-Fa-f]{8})"\s*>([^<]*)</Data>""").find(text) ?: return null
        val hex = match.groupValues[2].replace(Regex("\\s+"), "")
        if (!hex.matches(Regex("[0-9A-Fa-f]{64}"))) return null
        val key = hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        return if (checksum(key) == match.groupValues[1].uppercase(Locale.ROOT)) key else null
    }

    /** Herstelcode van het noodblad terug naar de sleutel; null als de code niet klopt. */
    fun keyFromRecoveryCode(code: String, check: String): ByteArray? {
        val clean = code.replace(Regex("[\\s-]"), "").uppercase(Locale.ROOT).replace('O', '0')
        val cleanCheck = check.replace(Regex("[\\s-]"), "").uppercase(Locale.ROOT).replace('O', '0')
        if (!clean.matches(Regex("[0-9A-F]{64}")) || !cleanCheck.matches(Regex("[0-9A-F]{8}"))) return null
        val key = clean.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        return if (checksum(key) == cleanCheck) key else null
    }
}

object Generator {
    private const val LOWER = "abcdefghijklmnopqrstuvwxyz"
    private const val UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    private const val DIGITS = "0123456789"
    private const val SYMBOLS = "!@#$%^&*()-_=+[]{};:,.?/~"
    private val AMBIGUOUS = "0O1lI|`'\"".toSet()
    private val random = SecureRandom()

    data class Options(
        val length: Int = 20,
        val lower: Boolean = true,
        val upper: Boolean = true,
        val digits: Boolean = true,
        val symbols: Boolean = true,
        val avoidAmbiguous: Boolean = true,
    )

    fun generate(options: Options = Options()): String {
        val pools = buildList {
            if (options.lower) add(LOWER)
            if (options.upper) add(UPPER)
            if (options.digits) add(DIGITS)
            if (options.symbols) add(SYMBOLS)
            if (isEmpty()) add(LOWER)
        }.map { pool -> if (options.avoidAmbiguous) pool.filterNot { it in AMBIGUOUS } else pool }
        val length = options.length.coerceIn(8, 128)
        val alphabet = pools.joinToString("")
        val chars = pools.map { it[random.nextInt(it.length)] }.toMutableList()
        while (chars.size < length) chars.add(alphabet[random.nextInt(alphabet.length)])
        for (i in chars.indices.reversed()) {
            val j = random.nextInt(i + 1)
            val tmp = chars[i]; chars[i] = chars[j]; chars[j] = tmp
        }
        return chars.joinToString("")
    }
}

/** Woordenzin als "Fiets-Molen-Zeeland-47": 4096 Nederlandse woorden (12 bits per woord), zoals op Windows. */
object Passphrase {
    const val MIN_WORDS = 3
    const val MAX_WORDS = 10
    private val random = SecureRandom()
    @Volatile private var words: List<String>? = null

    data class Options(
        val words: Int = 4,
        val separator: String = "-",
        val capitalize: Boolean = true,
        val number: Boolean = true,
    )

    private fun words(context: android.content.Context): List<String> = words ?: synchronized(this) {
        words ?: context.assets.open("words_nl.txt").bufferedReader().use { it.readLines() }
            .map { it.trim() }.filter { it.isNotEmpty() }.also { words = it }
    }

    fun generate(context: android.content.Context, options: Options = Options()): String {
        val list = words(context)
        val chosen = (1..options.words.coerceIn(MIN_WORDS, MAX_WORDS)).map { list[random.nextInt(list.size)] }
            .map { if (options.capitalize) it.replaceFirstChar { c -> c.uppercaseChar() } else it }
            .toMutableList()
        if (options.number) chosen += (random.nextInt(90) + 10).toString()
        return chosen.joinToString(options.separator)
    }
}

/**
 * Eenvoudige sterkte-inschatting (0-4) op basis van lengte, tekensoorten en herhaling.
 * Bewust streng: herhalingen en reeksen tellen nauwelijks mee.
 */
object Strength {
    const val MASTER_MIN = 3
    private val COMMON = setOf(
        "password", "wachtwoord", "welkom", "qwerty", "azerty", "123456", "letmein", "admin", "iloveyou", "geheim",
    )

    fun score(password: String): Int {
        if (password.isEmpty()) return 0
        val lower = password.lowercase(Locale.ROOT)
        if (COMMON.any { lower.contains(it) } && password.length < 16) return 0
        var pool = 0
        if (password.any { it.isLowerCase() }) pool += 26
        if (password.any { it.isUpperCase() }) pool += 26
        if (password.any { it.isDigit() }) pool += 10
        if (password.any { !it.isLetterOrDigit() }) pool += 32
        // Unieke "stappen": herhaalde tekens en oplopende reeksen tellen half mee
        var effective = 0.0
        for (i in password.indices) {
            val c = password[i]
            val prev = if (i > 0) password[i - 1] else null
            effective += when {
                prev == c -> 0.2
                prev != null && (c.code - prev.code == 1 || prev.code - c.code == 1) -> 0.4
                else -> 1.0
            }
        }
        val bits = effective * (Math.log(pool.toDouble().coerceAtLeast(2.0)) / Math.log(2.0))
        return when {
            bits < 30 -> 0
            bits < 45 -> 1
            bits < 60 -> 2
            bits < 80 -> 3
            else -> 4
        }
    }

    fun label(score: Int): String = when (score) {
        0 -> T("Zeer zwak", "Very weak")
        1 -> T("Zwak", "Weak")
        2 -> T("Redelijk", "Fair")
        3 -> T("Sterk", "Strong")
        else -> T("Zeer sterk", "Very strong")
    }
}
