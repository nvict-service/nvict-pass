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
 * De geopende database voor de hele app: het hoofdscherm en de invuldienst gebruiken dezelfde.
 * Vergrendelt vanzelf als de app langer dan de ingestelde tijd niet in beeld is geweest.
 */
object Session {
    @Volatile
    private var opened: Vault? = null

    /** Tijdstip (klok die doorloopt in slaapstand) waarop de database op slot moet; 0 = niet gepland. */
    @Volatile
    private var lockAt = 0L

    /** De open database, of null. Is de vergrendeltijd verstreken (ook als het toestel sliep), dan gaat hij eerst op slot. */
    val vault: Vault?
        get() {
            val deadline = lockAt
            if (deadline != 0L && opened != null && SystemClock.elapsedRealtime() >= deadline) appContext?.let(::close)
            return opened
        }

    /** Alles wat de database wijzigt, loopt na elkaar via deze lock. */
    val lock = Mutex()

    private val _version = MutableStateFlow(0)
    /** Telt op bij elke wijziging (openen, vergrendelen, opslaan), zodat schermen kunnen bijwerken. */
    val version: StateFlow<Int> = _version

    private val handler = Handler(Looper.getMainLooper())
    private var appContext: Context? = null
    private val autoLock = Runnable { appContext?.let(::close) }

    fun open(context: Context, opened: Vault) {
        appContext = context.applicationContext
        lockAt = 0L
        this.opened = opened
        changed()
    }

    fun close(context: Context) {
        handler.removeCallbacks(autoLock)
        lockAt = 0L
        opened = null
        clearAttachmentCache(context)
        changed()
    }

    fun changed() {
        _version.value = _version.value + 1
    }

    /** De app gaat uit beeld: na [minutes] minuten vergrendelen (0 = meteen). */
    fun backgrounded(context: Context, minutes: Int) {
        appContext = context.applicationContext
        handler.removeCallbacks(autoLock)
        if (opened == null) return
        if (minutes <= 0) {
            close(context)
        } else {
            // De timer loopt niet door als het toestel slaapt; daarom ook het tijdstip bewaren en dat steeds controleren
            lockAt = SystemClock.elapsedRealtime() + minutes * 60_000L
            handler.postDelayed(autoLock, minutes * 60_000L)
        }
    }

    fun foregrounded() {
        vault // vergrendelt als de tijd intussen verstreken is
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
