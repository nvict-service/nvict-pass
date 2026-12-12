package nl.nvict.pass.data

import android.content.Context
import android.os.Handler
import android.os.Looper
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
    var vault: Vault? = null
        private set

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
        vault = opened
        changed()
    }

    fun close(context: Context) {
        handler.removeCallbacks(autoLock)
        vault = null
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
        if (vault == null) return
        if (minutes <= 0) close(context) else handler.postDelayed(autoLock, minutes * 60_000L)
    }

    fun foregrounded() {
        handler.removeCallbacks(autoLock)
    }

    /** Map voor geopende bijlagen; wordt bij vergrendelen leeggemaakt. */
    fun attachmentDir(context: Context): File = File(context.cacheDir, "attachments").apply { mkdirs() }

    private fun clearAttachmentCache(context: Context) {
        try {
            File(context.cacheDir, "attachments").deleteRecursively()
        } catch (_: Exception) {
        }
    }
}
