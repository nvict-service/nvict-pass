package nl.nvict.pass.security

import android.content.Context
import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyPermanentlyInvalidatedException
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.biometric.BiometricManager
import nl.nvict.pass.data.Secret
import nl.nvict.pass.data.Vault
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Ontgrendelen met vingerafdruk of gezicht.
 *
 * Het wachtwoord (en sleutelbestand) wordt versleuteld met een sleutel in de Android Keystore
 * (hardware). Die sleutel is alleen te gebruiken direct na een geslaagde biometrische controle
 * en wordt ongeldig zodra er een vingerafdruk wordt toegevoegd. Na het ingestelde aantal
 * dagen is de koppeling verlopen en vraagt de app weer het hoofdwachtwoord (0 dagen = nooit).
 */
object BiometricVault {
    private const val KEY_ALIAS = "nvict_pass_biometric"
    private const val PREFS = "nvict_pass_biometric"

    enum class Status { NONE, VALID, EXPIRED }

    fun available(context: Context): Boolean =
        BiometricManager.from(context).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) ==
            BiometricManager.BIOMETRIC_SUCCESS

    private fun id(uri: String) = Vault.sha256(uri.toByteArray()).take(24)

    fun status(context: Context, uri: String, days: Int): Status {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(id(uri), null)
            ?: return Status.NONE
        val created = try { JSONObject(raw).getLong("created") } catch (_: Exception) { return Status.NONE }
        if (days <= 0) return Status.VALID // "Nooit": het hoofdwachtwoord wordt niet meer gevraagd
        val ageDays = (System.currentTimeMillis() - created) / 86_400_000.0
        return if (ageDays > days) Status.EXPIRED else Status.VALID
    }

    fun forget(context: Context, uri: String) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().remove(id(uri)).apply()
    }

    /** Cipher om te versleutelen; wordt pas bruikbaar na de biometrische controle. */
    fun encryptCipher(): Cipher {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        try {
            cipher.init(Cipher.ENCRYPT_MODE, key())
        } catch (e: KeyPermanentlyInvalidatedException) {
            deleteKey()
            cipher.init(Cipher.ENCRYPT_MODE, key())
        }
        return cipher
    }

    /** Cipher om te ontsleutelen, of null als de koppeling ongeldig is geworden. */
    fun decryptCipher(context: Context, uri: String): Cipher? {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(id(uri), null) ?: return null
        return try {
            val iv = Base64.decode(JSONObject(raw).getString("iv"), Base64.NO_WRAP)
            Cipher.getInstance("AES/GCM/NoPadding").apply {
                init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
            }
        } catch (e: KeyPermanentlyInvalidatedException) {
            deleteKey()
            forget(context, uri)
            null
        } catch (e: Exception) {
            forget(context, uri)
            null
        }
    }

    fun store(context: Context, uri: String, cipher: Cipher, secret: Secret) {
        val payload = ByteArrayOutputStream().use { bytes ->
            DataOutputStream(bytes).use { out ->
                out.writeUTF(secret.password)
                val keyfile = secret.keyfile
                out.writeInt(keyfile?.size ?: -1)
                if (keyfile != null) out.write(keyfile)
            }
            bytes.toByteArray()
        }
        val encrypted = cipher.doFinal(payload)
        payload.fill(0)
        val record = JSONObject()
            .put("iv", Base64.encodeToString(cipher.iv, Base64.NO_WRAP))
            .put("ct", Base64.encodeToString(encrypted, Base64.NO_WRAP))
            .put("created", System.currentTimeMillis())
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(id(uri), record.toString()).apply()
    }

    fun load(context: Context, uri: String, cipher: Cipher): Secret? {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(id(uri), null) ?: return null
        return try {
            val ct = Base64.decode(JSONObject(raw).getString("ct"), Base64.NO_WRAP)
            val payload = cipher.doFinal(ct)
            DataInputStream(ByteArrayInputStream(payload)).use { input ->
                val password = input.readUTF()
                val size = input.readInt()
                val keyfile = if (size >= 0) ByteArray(size).also { input.readFully(it) } else null
                payload.fill(0)
                Secret(password, keyfile)
            }
        } catch (e: Exception) {
            forget(context, uri)
            null
        }
    }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val builder = KeyGenParameterSpec.Builder(
            KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setUserAuthenticationRequired(true)
            .setInvalidatedByBiometricEnrollment(true)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            builder.setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG)
        }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(builder.build())
        return generator.generateKey()
    }

    private fun deleteKey() {
        try {
            KeyStore.getInstance("AndroidKeyStore").apply { load(null) }.deleteEntry(KEY_ALIAS)
        } catch (_: Exception) {
        }
    }
}
