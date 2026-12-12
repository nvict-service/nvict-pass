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

    var biometricDays: Int
        get() = prefs.getInt("biometric_days", 7)
        set(value) = prefs.edit().putInt("biometric_days", value).apply()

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
                )
            }
        } catch (_: Exception) {
            emptyList()
        }
    }

    fun find(uri: String): RecentDatabase? = recent().firstOrNull { it.uri == uri }

    fun remember(item: RecentDatabase) {
        val list = listOf(item) + recent().filter { it.uri != item.uri }
        save(list.take(8))
    }

    fun forget(uri: String) = save(recent().filter { it.uri != uri })

    private fun save(list: List<RecentDatabase>) {
        val array = JSONArray()
        list.forEach {
            array.put(JSONObject().apply {
                put("uri", it.uri)
                put("name", it.name)
                put("keyfile", it.keyfileUri)
                put("biometric", it.useBiometric)
            })
        }
        prefs.edit().putString("recent", array.toString()).apply()
    }
}
