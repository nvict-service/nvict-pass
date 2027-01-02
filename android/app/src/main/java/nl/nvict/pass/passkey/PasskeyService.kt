package nl.nvict.pass.passkey

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.CancellationSignal
import android.os.OutcomeReceiver
import androidx.annotation.RequiresApi
import androidx.credentials.exceptions.ClearCredentialException
import androidx.credentials.exceptions.CreateCredentialException
import androidx.credentials.exceptions.CreateCredentialUnknownException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.provider.BeginCreateCredentialRequest
import androidx.credentials.provider.BeginCreateCredentialResponse
import androidx.credentials.provider.BeginCreatePublicKeyCredentialRequest
import androidx.credentials.provider.BeginGetCredentialRequest
import androidx.credentials.provider.BeginGetCredentialResponse
import androidx.credentials.provider.BeginGetPublicKeyCredentialOption
import androidx.credentials.provider.CreateEntry
import androidx.credentials.provider.CredentialEntry
import androidx.credentials.provider.CredentialProviderService
import androidx.credentials.provider.ProviderClearCredentialStateRequest
import androidx.credentials.provider.PublicKeyCredentialEntry
import nl.nvict.pass.data.Passkeys
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.T
import java.util.UUID

/**
 * NVict Pass als passkey-provider van Android (Instellingen › Wachtwoorden, passkeys en accounts). Android vraagt
 * eerst welke passkeys er zijn of waar een nieuwe kan worden opgeslagen; het echte werk (ontgrendelen, bevestigen,
 * ondertekenen) gebeurt in [PasskeyActivity].
 */
@RequiresApi(Build.VERSION_CODES.UPSIDE_DOWN_CAKE)
class PasskeyService : CredentialProviderService() {

    override fun onBeginGetCredentialRequest(
        request: BeginGetCredentialRequest,
        cancellationSignal: CancellationSignal,
        callback: OutcomeReceiver<BeginGetCredentialResponse, GetCredentialException>,
    ) {
        val entries = mutableListOf<CredentialEntry>()
        val caller = request.callingAppInfo?.let { info -> try { Caller.resolve(this, info) } catch (_: Exception) { null } }
        for (option in request.beginGetCredentialOptions.filterIsInstance<BeginGetPublicKeyCredentialOption>()) {
            val vaults = Session.vaults
            if (vaults.isEmpty()) {
                // Kluis op slot: één regel om te ontgrendelen; daarna kiest het scherm de passkey
                entries += PublicKeyCredentialEntry(
                    context = this,
                    username = T("NVict Pass ontgrendelen", "Unlock NVict Pass"),
                    pendingIntent = pending(this, PasskeyActivity.MODE_GET, null),
                    beginGetPublicKeyCredentialOption = option,
                    displayName = T("Passkey uit je kluis gebruiken", "Use a passkey from your vault"),
                )
                continue
            }
            val found = try {
                val rpHost = caller?.webHost ?: org.json.JSONObject(option.requestJson).optString("rpId")
                // Uit alle open databases (tabbladen)
                Passkeys.matching(option.requestJson, rpHost, vaults.flatMap { it.passkeys() }).second
            } catch (_: Exception) {
                emptyList()
            }
            found.forEach { passkey ->
                entries += PublicKeyCredentialEntry(
                    context = this,
                    username = passkey.username.ifBlank { passkey.title.ifBlank { passkey.rpId } },
                    pendingIntent = pending(this, PasskeyActivity.MODE_GET, passkey.entryUuid),
                    beginGetPublicKeyCredentialOption = option,
                    displayName = passkey.title.ifBlank { passkey.rpId },
                )
            }
        }
        callback.onResult(BeginGetCredentialResponse(credentialEntries = entries))
    }

    override fun onBeginCreateCredentialRequest(
        request: BeginCreateCredentialRequest,
        cancellationSignal: CancellationSignal,
        callback: OutcomeReceiver<BeginCreateCredentialResponse, CreateCredentialException>,
    ) {
        if (request !is BeginCreatePublicKeyCredentialRequest) {
            callback.onError(CreateCredentialUnknownException(T("Alleen passkeys", "Passkeys only")))
            return
        }
        val name = Session.vault?.name?.ifBlank { null } ?: "NVict Pass"
        callback.onResult(BeginCreateCredentialResponse(createEntries = listOf(
            CreateEntry(
                accountName = name,
                pendingIntent = pending(this, PasskeyActivity.MODE_CREATE, null),
                description = T("Passkey opslaan in NVict Pass", "Save passkey in NVict Pass"),
            ),
        )))
    }

    override fun onClearCredentialStateRequest(
        request: ProviderClearCredentialStateRequest,
        cancellationSignal: CancellationSignal,
        callback: OutcomeReceiver<Void?, ClearCredentialException>,
    ) {
        callback.onResult(null)
    }

    companion object {
        fun pending(context: Context, mode: String, entry: UUID?): PendingIntent {
            val intent = Intent(context, PasskeyActivity::class.java)
                .putExtra(PasskeyActivity.EXTRA_MODE, mode)
                .apply { entry?.let { putExtra(PasskeyActivity.EXTRA_ENTRY, it.toString()) } }
            val code = (mode + (entry?.toString() ?: "")).hashCode()
            return PendingIntent.getActivity(context, code, intent,
                PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }
    }
}
