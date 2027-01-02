package nl.nvict.pass.autofill

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.CancellationSignal
import android.service.autofill.AutofillService
import android.service.autofill.Dataset
import android.service.autofill.FillCallback
import android.service.autofill.FillRequest
import android.service.autofill.FillResponse
import android.service.autofill.SaveCallback
import android.service.autofill.SaveInfo
import android.service.autofill.SaveRequest
import android.view.autofill.AutofillValue
import android.widget.RemoteViews
import nl.nvict.pass.R
import nl.nvict.pass.data.Browsers
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.T

/**
 * Invuldienst: herkent inlogvelden in apps en browsers.
 * - Database open: de passende items staan direct in de lijst, plus "Zoeken in NVict Pass".
 * - Database dicht: één regel "Ontgrendel NVict Pass"; daarna kies je het item.
 * - Na het inloggen biedt Android aan de gegevens op te slaan in de database.
 */
class PassAutofillService : AutofillService() {

    override fun onFillRequest(request: FillRequest, cancellationSignal: CancellationSignal, callback: FillCallback) {
        val structures = request.fillContexts.map { it.structure }
        val form = (try { FormParser.parse(structures) } catch (_: Exception) { null })?.let(::trusted)
        if (form == null || form.isEmpty || form.packageName == packageName) {
            callback.onSuccess(null)
            return
        }
        val response = FillResponse.Builder()
        val vaults = Session.vaults
        if (vaults.isNotEmpty()) {
            // Uit alle open databases (tabbladen). Op een onversleutelde pagina (http) staat er niets direct klaar;
            // kiezen kan nog wel via NVict Pass
            val matches = if (form.insecure) emptyList()
            else vaults.flatMap { v -> try { Matcher.find(v.entries(), form) } catch (_: Exception) { emptyList() } }
            matches.take(MAX_DIRECT).forEach { entry -> response.addDataset(dataset(this, form, entry)) }
            response.addDataset(authDataset(form, AutofillActivity.MODE_PICK,
                T("Zoeken in NVict Pass…", "Search in NVict Pass…"), vaults.joinToString(", ") { it.name }))
        } else {
            response.addDataset(authDataset(form, AutofillActivity.MODE_PICK,
                T("Ontgrendel NVict Pass", "Unlock NVict Pass"), T("om in te vullen", "to fill in")))
        }
        if (form.passwordIds.isNotEmpty()) {
            val type = if (form.usernameIds.isNotEmpty()) SaveInfo.SAVE_DATA_TYPE_USERNAME or SaveInfo.SAVE_DATA_TYPE_PASSWORD
            else SaveInfo.SAVE_DATA_TYPE_PASSWORD
            val save = SaveInfo.Builder(type, form.passwordIds.toTypedArray())
                .setFlags(SaveInfo.FLAG_SAVE_ON_ALL_VIEWS_INVISIBLE)
            if (form.usernameIds.isNotEmpty()) save.setOptionalIds(form.usernameIds.toTypedArray())
            response.setSaveInfo(save.build())
        }
        try {
            callback.onSuccess(response.build())
        } catch (_: Exception) {
            callback.onSuccess(null)
        }
    }

    override fun onSaveRequest(request: SaveRequest, callback: SaveCallback) {
        val form = (try { FormParser.parse(request.fillContexts.map { it.structure }) } catch (_: Exception) { null })?.let(::trusted)
        val password = form?.password
        if (form == null || password.isNullOrEmpty()) {
            callback.onSuccess()
            return
        }
        val intent = Intent(this, AutofillActivity::class.java)
            .putExtra(AutofillActivity.EXTRA_MODE, AutofillActivity.MODE_SAVE)
            .putExtra(AutofillActivity.EXTRA_DOMAIN, form.webDomain)
            .putExtra(AutofillActivity.EXTRA_PACKAGE, form.packageName)
            .putExtra(AutofillActivity.EXTRA_TITLE, form.windowTitle)
            .putExtra(AutofillActivity.EXTRA_USERNAME, form.username ?: "")
            .putExtra(AutofillActivity.EXTRA_PASSWORD, password)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            callback.onSuccess(pendingIntent(intent).intentSender)
        } else {
            try {
                startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } catch (_: Exception) {
            }
            callback.onSuccess()
        }
    }

    /** Het webadres telt alleen als een vertrouwde browser het meldt; bij elke andere app telt de app zelf. */
    private fun trusted(form: LoginForm): LoginForm =
        if (form.webDomain == null || Browsers.isTrusted(this, form.packageName)) form
        else form.copy(webDomain = null, insecure = false)

    /** Regel die eerst NVict Pass opent (ontgrendelen en/of een item kiezen). */
    private fun authDataset(form: LoginForm, mode: String, title: String, subtitle: String): Dataset {
        val intent = AutofillActivity.intent(this, mode, form)
        val builder = Dataset.Builder(presentation(this, title, subtitle))
        form.allIds.forEach { builder.setValue(it, null as AutofillValue?) }
        builder.setAuthentication(pendingIntent(intent).intentSender)
        return builder.build()
    }

    private fun pendingIntent(intent: Intent): PendingIntent =
        PendingIntent.getActivity(this, nextRequestCode(), intent,
            PendingIntent.FLAG_CANCEL_CURRENT or PendingIntent.FLAG_MUTABLE)

    companion object {
        private const val MAX_DIRECT = 5
        private var requestCode = 1000

        @Synchronized
        private fun nextRequestCode(): Int = ++requestCode

        fun presentation(context: Context, title: String, subtitle: String): RemoteViews =
            RemoteViews(context.packageName, R.layout.autofill_item).apply {
                setTextViewText(R.id.autofill_title, title)
                setTextViewText(R.id.autofill_subtitle, subtitle)
            }

        /** Dataset met de echte waarden van een item. */
        fun dataset(context: Context, form: LoginForm, entry: EntryItem): Dataset {
            val builder = Dataset.Builder(presentation(context, entry.title.ifBlank { entry.username }, entry.username))
            form.usernameIds.forEach { builder.setValue(it, AutofillValue.forText(entry.username)) }
            form.passwordIds.forEach { builder.setValue(it, AutofillValue.forText(entry.password)) }
            return builder.build()
        }
    }
}
