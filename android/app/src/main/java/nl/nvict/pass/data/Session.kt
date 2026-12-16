package nl.nvict.pass.data

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import java.io.File

/**
 * De geopende databases voor de hele app (meerdere tegelijk, elk in een eigen tabblad): het hoofdscherm, de
 * invuldienst en de passkeys gebruiken dezelfde. Vergrendelen vanzelf (allemaal) als de app langer dan de ingestelde
 * tijd niet in beeld is geweest.
 */
object Session {
    /** Open databases per adres, in de volgorde waarin ze geopend zijn. */
    private val opened = LinkedHashMap<String, Vault>()

    /** Database van het tabblad vooraan (voor opslaan via de invuldienst en nieuwe passkeys). */
    @Volatile
    private var active: String? = null

    /** Tijdstip (klok die doorloopt in slaapstand) waarop alles op slot moet; 0 = niet gepland. */
    @Volatile
    private var lockAt = 0L

    private fun checkDeadline() {
        val deadline = lockAt
        if (deadline != 0L && SystemClock.elapsedRealtime() >= deadline && synchronized(opened) { opened.isNotEmpty() }) {
            appContext?.let(::close)
        }
    }

    /** De database vooraan, anders de eerste open database, of null. Is de vergrendeltijd verstreken (ook als het
     *  toestel sliep), dan gaat alles eerst op slot. */
    val vault: Vault?
        get() {
            checkDeadline()
            return synchronized(opened) { active?.let { opened[it] } ?: opened.values.firstOrNull() }
        }

    /** Alle open databases; de database vooraan eerst. */
    val vaults: List<Vault>
        get() {
            checkDeadline()
            return synchronized(opened) {
                val first = active?.let { opened[it] }
                listOfNotNull(first) + opened.values.filter { it !== first }
            }
        }

    /** De open database met dit adres, of null. */
    fun get(uri: String): Vault? {
        checkDeadline()
        return synchronized(opened) { opened[uri] }
    }

    /** De open database waarin dit item staat. */
    fun owner(entry: java.util.UUID): Vault? = vaults.firstOrNull { v -> v.entries().any { it.uuid == entry } }

    /** Alles wat een database wijzigt, loopt na elkaar via deze lock. */
    val lock = Mutex()

    private val _version = MutableStateFlow(0)
    /** Telt op bij elke wijziging (openen, vergrendelen, opslaan), zodat schermen kunnen bijwerken. */
    val version: StateFlow<Int> = _version

    private val handler = Handler(Looper.getMainLooper())
    private var appContext: Context? = null
    private val autoLock = Runnable { appContext?.let(::close) }

    /** Database openen (naast de andere) en vooraan zetten. */
    fun open(context: Context, opened: Vault) {
        appContext = context.applicationContext
        lockAt = 0L
        val uri = opened.uri.toString()
        synchronized(this.opened) { this.opened[uri] = opened }
        active = uri
        changed()
    }

    /** Welke database vooraan staat (tabblad gekozen). */
    fun setActive(uri: String?) {
        active = uri
    }

    /** Alle databases vergrendelen. */
    fun close(context: Context) {
        handler.removeCallbacks(autoLock)
        lockAt = 0L
        synchronized(opened) { opened.clear() }
        clearAttachmentCache(context)
        changed()
    }

    /** Eén database vergrendelen; geopende bijlagen worden gewist. */
    fun close(context: Context, uri: String) {
        val empty = synchronized(opened) { opened.remove(uri); opened.isEmpty() }
        if (empty) {
            handler.removeCallbacks(autoLock)
            lockAt = 0L
        }
        clearAttachmentCache(context)
        changed()
    }

    fun changed() {
        _version.value = _version.value + 1
    }

    /** De app gaat uit beeld: na [minutes] minuten alles vergrendelen (0 = meteen). */
    fun backgrounded(context: Context, minutes: Int) {
        appContext = context.applicationContext
        handler.removeCallbacks(autoLock)
        if (synchronized(opened) { opened.isEmpty() }) return
        if (minutes <= 0) {
            close(context)
        } else {
            // De timer loopt niet door als het toestel slaapt; daarom ook het tijdstip bewaren en dat steeds controleren
            lockAt = SystemClock.elapsedRealtime() + minutes * 60_000L
            handler.postDelayed(autoLock, minutes * 60_000L)
        }
    }

    fun foregrounded() {
        checkDeadline() // vergrendelt als de tijd intussen verstreken is
        handler.removeCallbacks(autoLock)
        lockAt = 0L
    }

    /** Map voor geopende bijlagen; wordt bij vergrendelen leeggemaakt. */
    fun attachmentDir(context: Context): File = File(context.cacheDir, "attachments").apply { mkdirs() }

    fun clearAttachmentCache(context: Context) {
        try {
            File(context.cacheDir, "attachments").deleteRecursively()
        } catch (_: Exception) {
        }
    }
}
