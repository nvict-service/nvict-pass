package nl.nvict.pass.data

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject

data class RecentDatabase(
    val uri: String,
    val name: String,
    val keyfileUri: String = "",
    val useBiometric: Boolean = false,
    val favorite: Boolean = false,
)

/** Instellingen en recent geopende databases (geen wachtwoorden). */
class Prefs(context: Context) {
    private val prefs: SharedPreferences = context.getSharedPreferences("nvict_pass", Context.MODE_PRIVATE)

    /** Databases die als tabblad open stonden (adressen, in volgorde), en welk tabblad vooraan stond. */
    var openTabs: List<String>
        get() = (prefs.getString("open_tabs", "") ?: "").split('\n').filter { it.isNotBlank() }
        set(value) = prefs.edit().putString("open_tabs", value.joinToString("\n")).apply()

    var activeTab: String
        get() = prefs.getString("active_tab", "") ?: ""
        set(value) = prefs.edit().putString("active_tab", value).apply()

    var autolockMinutes: Int
        get() = prefs.getInt("autolock_minutes", 5)
        set(value) = prefs.edit().putInt("autolock_minutes", value).apply()

    var clipboardSeconds: Int
        get() = prefs.getInt("clipboard_seconds", 30)
        set(value) = prefs.edit().putInt("clipboard_seconds", value).apply()

    /** Na hoeveel dagen het hoofdwachtwoord weer gevraagd wordt; 0 = nooit. */
    var biometricDays: Int
        get() = prefs.getInt("biometric_days", 7)
        set(value) = prefs.edit().putInt("biometric_days", value).apply()

    /** Laatst gebruikte dagenaantal, om terug te zetten als "nooit" weer uit gaat. */
    var biometricDaysLast: Int
        get() = prefs.getInt("biometric_days_last", 7)
        set(value) = prefs.edit().putInt("biometric_days_last", value).apply()

    /** Is na de installatie al aangeboden om de invuldienst aan te zetten? */
    var autofillOffered: Boolean
        get() = prefs.getBoolean("autofill_offered", false)
        set(value) = prefs.edit().putBoolean("autofill_offered", value).apply()

    /** Laatst gekozen groep bij opslaan via de invuldienst. */
    var autofillGroup: String
        get() = prefs.getString("autofill_group", "") ?: ""
        set(value) = prefs.edit().putString("autofill_group", value).apply()

    /** Weergave (thema, accentkleur, lijst, tekstgrootte, pictogrammen). */
    var appearance: Appearance
        get() = Appearance(
            theme = prefs.getString("look_theme", null) ?: "system",
            accent = prefs.getString("look_accent", null) ?: "blue",
            density = prefs.getString("look_density", null) ?: "normal",
            textSize = prefs.getString("look_text", null) ?: "normal",
            details = prefs.getString("look_details", null) ?: "both",
            icons = prefs.getString("look_icons", null) ?: "letter",
            sort = prefs.getString("look_sort", null) ?: "name",
            favoritesTop = prefs.getBoolean("look_favorites_top", true),
            readable = prefs.getBoolean("look_readable", true),
            allowScreenshots = prefs.getBoolean("allow_screenshots", false),
            keepScreenOn = prefs.getBoolean("keep_screen_on", true),
            qrCodes = prefs.getBoolean("qr_codes", false),
        )
        set(value) = prefs.edit()
            .putString("look_theme", value.theme)
            .putString("look_accent", value.accent)
            .putString("look_density", value.density)
            .putString("look_text", value.textSize)
            .putString("look_details", value.details)
            .putString("look_icons", value.icons)
            .putString("look_sort", value.sort)
            .putBoolean("look_favorites_top", value.favoritesTop)
            .putBoolean("look_readable", value.readable)
            .putBoolean("allow_screenshots", value.allowScreenshots)
            .putBoolean("keep_screen_on", value.keepScreenOn)
            .putBoolean("qr_codes", value.qrCodes)
            .apply()

    /** Map (SAF-boom) voor de automatische back-up; leeg = uit. */
    var autoBackupFolder: String
        get() = prefs.getString("auto_backup_folder", "") ?: ""
        set(value) = prefs.edit().putString("auto_backup_folder", value).apply()

    var autoBackupAt: Long
        get() = prefs.getLong("auto_backup_at", 0L)
        set(value) = prefs.edit().putLong("auto_backup_at", value).apply()

    var autoBackupError: String
        get() = prefs.getString("auto_backup_error", "") ?: ""
        set(value) = prefs.edit().putString("auto_backup_error", value).apply()

    /** Laatst gekozen instellingen van de generator voor woordenzinnen. */
    var passphraseWords: Int
        get() = prefs.getInt("passphrase_words", 4)
        set(value) = prefs.edit().putInt("passphrase_words", value).apply()

    /** Laatst geopend/gekopieerd per item (alleen op dit toestel), voor sorteren op "laatst gebruikt". */
    fun usedAt(): Map<String, Long> {
        val raw = prefs.getString("used_at", null) ?: return emptyMap()
        return try {
            val o = JSONObject(raw)
            o.keys().asSequence().associateWith { o.getLong(it) }
        } catch (_: Exception) {
            emptyMap()
        }
    }

    fun markUsed(uuid: String) {
        val map = usedAt().toMutableMap()
        map[uuid] = System.currentTimeMillis()
        val keep = map.entries.sortedByDescending { it.value }.take(500)
        prefs.edit().putString("used_at", JSONObject().apply { keep.forEach { put(it.key, it.value) } }.toString()).apply()
    }

    /** Recent geopende databases, meest recente eerst. */
    fun recent(): List<RecentDatabase> {
        val raw = prefs.getString("recent", null) ?: return emptyList()
        return try {
            val array = JSONArray(raw)
            (0 until array.length()).map { i ->
                val o = array.getJSONObject(i)
                RecentDatabase(
                    uri = o.getString("uri"),
                    name = o.optString("name"),
                    keyfileUri = o.optString("keyfile"),
                    useBiometric = o.optBoolean("biometric"),
                    favorite = o.optBoolean("favorite"),
                )
            }
        } catch (_: Exception) {
            emptyList()
        }
    }

    fun favorites(): List<RecentDatabase> = recent().filter { it.favorite }

    fun find(uri: String): RecentDatabase? = recent().firstOrNull { it.uri == uri }

    /** Bovenaan de lijst zetten (favoriet blijft behouden). */
    fun remember(item: RecentDatabase) {
        val old = find(item.uri)
        val merged = item.copy(favorite = item.favorite || old?.favorite == true)
        val rest = recent().filter { it.uri != item.uri }
        // Favorieten vallen nooit uit de lijst; van de rest blijven er 8 staan
        val keep = rest.filter { it.favorite } + rest.filter { !it.favorite }.take(8)
        save(listOf(merged) + rest.filter { it in keep })
    }

    fun setFavorite(uri: String, favorite: Boolean) =
        save(recent().map { if (it.uri == uri) it.copy(favorite = favorite) else it })

    fun forget(uri: String) = save(recent().filter { it.uri != uri })

    private fun save(list: List<RecentDatabase>) {
        val array = JSONArray()
        list.forEach {
            array.put(JSONObject().apply {
                put("uri", it.uri)
                put("name", it.name)
                put("keyfile", it.keyfileUri)
                put("biometric", it.useBiometric)
                put("favorite", it.favorite)
            })
        }
        prefs.edit().putString("recent", array.toString()).apply()
    }
}
