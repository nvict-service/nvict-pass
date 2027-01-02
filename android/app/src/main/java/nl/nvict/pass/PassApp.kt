package nl.nvict.pass

import android.app.Application
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.ProcessLifecycleOwner
import nl.nvict.pass.data.Look
import nl.nvict.pass.data.Prefs
import nl.nvict.pass.data.Session

/** Vergrendelt de database als de app (hoofdscherm én invulscherm) een tijd niet in beeld is. */
class PassApp : Application() {
    override fun onCreate() {
        super.onCreate()
        val prefs = Prefs(this)
        Look.init(prefs)
        // Tijdelijke kopieën van bijlagen die na een afgebroken sessie zijn blijven staan
        Session.clearAttachmentCache(this)
        ProcessLifecycleOwner.get().lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onStart(owner: LifecycleOwner) = Session.foregrounded()
            override fun onStop(owner: LifecycleOwner) = Session.backgrounded(this@PassApp, prefs.autolockMinutes)
        })
    }
}
