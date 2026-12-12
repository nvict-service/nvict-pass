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
        )
        set(value) = prefs.edit()
            .putString("look_theme", value.theme)
            .putString("look_accent", value.accent)
            .putString("look_density", value.density)
            .putString("look_text", value.textSize)
            .putString("look_details", value.details)
            .putString("look_icons", value.icons)
            .apply()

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
