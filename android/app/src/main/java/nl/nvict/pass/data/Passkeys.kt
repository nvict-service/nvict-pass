package nl.nvict.pass.data

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.math.BigInteger
import java.net.URI
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.SecureRandom
import java.security.Signature
import java.security.interfaces.ECPublicKey
import java.security.interfaces.RSAPublicKey
import java.security.spec.ECGenParameterSpec
import java.security.spec.PKCS8EncodedKeySpec
import java.util.Base64
import java.util.Locale

/**
 * Passkeys (WebAuthn): maken en gebruiken, opgeslagen in de kluis zoals KeePassXC en KeePassDX dat doen
 * (extra velden KPEX_PASSKEY_*). Zelfde regels als `nvict_pass/core/passkeys.py`, zodat een passkey van de pc
 * ook op de telefoon werkt en andersom.
 */
object Passkeys {
    const val USERNAME = "KPEX_PASSKEY_USERNAME"
    const val CREDENTIAL_ID = "KPEX_PASSKEY_CREDENTIAL_ID"
    const val PRIVATE_KEY = "KPEX_PASSKEY_PRIVATE_KEY_PEM"
    const val RELYING_PARTY = "KPEX_PASSKEY_RELYING_PARTY"
    const val USER_HANDLE = "KPEX_PASSKEY_USER_HANDLE"
    const val FLAG_BE = "KPEX_PASSKEY_FLAG_BE"
    const val FLAG_BS = "KPEX_PASSKEY_FLAG_BS"
    private const val GENERATED_USER_ID = "KPEX_PASSKEY_GENERATED_USER_ID"
    private const val KPXC_USERNAME = "KPXC_PASSKEY_USERNAME"
    val PROTECTED = setOf(CREDENTIAL_ID, PRIVATE_KEY, USER_HANDLE)
    const val TAG = "Passkey"
    const val GROUP = "Passkeys"
    /** CustomData van het item: Android-apps (pakket|vingerafdruk) die deze passkey mogen gebruiken. */
    const val APPS_KEY = "NVictPass.PasskeyApps"

    const val ES256 = -7
    const val EDDSA = -8
    const val RS256 = -257
    private const val ID_BYTES = 32

    class PasskeyException(message: String) : Exception(message)

    fun isPasskeyField(name: String): Boolean {
        val upper = name.uppercase(Locale.ROOT)
        return upper.startsWith("KPEX_PASSKEY_") || upper.startsWith("KPXC_PASSKEY_")
    }

    private val random = SecureRandom()

    fun b64url(data: ByteArray): String = Base64.getUrlEncoder().withoutPadding().encodeToString(data)

    fun b64urlDecode(text: String): ByteArray =
        Base64.getUrlDecoder().decode(text.trim().replace('+', '-').replace('/', '_').trimEnd('='))

    fun sha256(data: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").digest(data)

    // ------------------------------------------------------------------ CBOR (alleen wat WebAuthn nodig heeft)

    private fun ByteArrayOutputStream.head(major: Int, value: Long) {
        val m = major shl 5
        when {
            value < 24 -> write(m or value.toInt())
            value < 0x100 -> { write(m or 24); write(value.toInt()) }
            value < 0x10000 -> { write(m or 25); write((value shr 8).toInt() and 0xFF); write(value.toInt() and 0xFF) }
            else -> { write(m or 26); for (s in 24 downTo 0 step 8) write(((value shr s) and 0xFF).toInt()) }
        }
    }

    fun cbor(value: Any): ByteArray {
        val out = ByteArrayOutputStream()
        fun enc(v: Any) {
            when (v) {
                is Int -> if (v >= 0) out.head(0, v.toLong()) else out.head(1, (-1L - v))
                is ByteArray -> { out.head(2, v.size.toLong()); out.write(v) }
                is String -> { val raw = v.toByteArray(Charsets.UTF_8); out.head(3, raw.size.toLong()); out.write(raw) }
                is Map<*, *> -> { out.head(5, v.size.toLong()); v.forEach { (k, x) -> enc(k!!); enc(x!!) } }
                else -> throw IllegalArgumentException(v.javaClass.name)
            }
        }
        enc(value)
        return out.toByteArray()
    }

    // ------------------------------------------------------------------ sleutels

    class NewKey(val privatePem: String, val cose: ByteArray, val spki: ByteArray, val alg: Int)

    private fun fixed(n: BigInteger, size: Int): ByteArray {
        val raw = n.toByteArray().let { if (it.size > size && it[0] == 0.toByte()) it.copyOfRange(it.size - size, it.size) else it }
        return if (raw.size >= size) raw else ByteArray(size - raw.size) + raw
    }

    private fun unsigned(n: BigInteger): ByteArray = n.toByteArray().let { if (it.size > 1 && it[0] == 0.toByte()) it.copyOfRange(1, it.size) else it }

    private fun pem(key: PrivateKey): String {
        val body = Base64.getMimeEncoder(64, "\n".toByteArray()).encodeToString(key.encoded)
        return "-----BEGIN PRIVATE KEY-----\n$body\n-----END PRIVATE KEY-----"
    }

    /** Nieuwe sleutel; voorkeur ES256 (P-256), anders EdDSA, anders RS256. */
    fun newKey(allowed: List<Int>): NewKey {
        val algs = allowed.ifEmpty { listOf(ES256, RS256) }
        if (ES256 in algs) {
            val gen = KeyPairGenerator.getInstance("EC")
            gen.initialize(ECGenParameterSpec("secp256r1"), random)
            val pair = gen.generateKeyPair()
            val pub = pair.public as ECPublicKey
            val cose = cbor(linkedMapOf(1 to 2, 3 to ES256, -1 to 1, -2 to fixed(pub.w.affineX, 32), -3 to fixed(pub.w.affineY, 32)))
            return NewKey(pem(pair.private), cose, pub.encoded, ES256)
        }
        if (EDDSA in algs) {
            try {
                val pair = KeyPairGenerator.getInstance("Ed25519").generateKeyPair()
                val raw = pair.public.encoded.takeLast(32).toByteArray()   // SPKI eindigt met de 32 bytes van de sleutel
                val cose = cbor(linkedMapOf(1 to 1, 3 to EDDSA, -1 to 6, -2 to raw))
                return NewKey(pem(pair.private), cose, pair.public.encoded, EDDSA)
            } catch (_: Exception) {
                // Ed25519 niet beschikbaar op dit toestel: verder met RSA als dat mag
            }
        }
        if (RS256 in algs) {
            val gen = KeyPairGenerator.getInstance("RSA")
            gen.initialize(2048, random)
            val pair = gen.generateKeyPair()
            val pub = pair.public as RSAPublicKey
            val cose = cbor(linkedMapOf(1 to 3, 3 to RS256, -1 to unsigned(pub.modulus), -2 to unsigned(pub.publicExponent)))
            return NewKey(pem(pair.private), cose, pub.encoded, RS256)
        }
        throw PasskeyException("No supported algorithm")
    }

    /** Handtekening met de privésleutel uit de kluis (EC = DER, zoals WebAuthn vraagt). */
    fun sign(privatePem: String, data: ByteArray): ByteArray {
        val der = Base64.getMimeDecoder().decode(
            privatePem.replace("-----BEGIN PRIVATE KEY-----", "").replace("-----END PRIVATE KEY-----", "").trim())
        val spec = PKCS8EncodedKeySpec(der)
        for ((algorithm, signature) in listOf("EC" to "SHA256withECDSA", "Ed25519" to "Ed25519", "RSA" to "SHA256withRSA")) {
            val key = try {
                KeyFactory.getInstance(algorithm).generatePrivate(spec)
            } catch (_: Exception) {
                continue
            }
            return Signature.getInstance(signature).run { initSign(key); update(data); sign() }
        }
        throw PasskeyException("Unsupported private key")
    }

    // ------------------------------------------------------------------ domeinen

    /** Het domein van een https-origin (of een fout). */
    fun effectiveDomain(origin: String): String {
        val uri = try { URI(origin) } catch (_: Exception) { throw PasskeyException("Invalid origin") }
        if (uri.scheme != "https" || uri.host.isNullOrBlank()) throw PasskeyException("Only https origins are allowed")
        val host = uri.host.lowercase(Locale.ROOT).trimEnd('.')
        if ('.' !in host || host.all { it.isDigit() || it == '.' || it == ':' }) throw PasskeyException("Origin is not a valid domain")
        return host
    }

    /** De relying party moet het domein zelf zijn of een hoger domein ervan (nooit een ander domein). */
    fun checkRpId(rpId: String?, host: String): String {
        if (rpId.isNullOrBlank()) return host
        val rp = rpId.lowercase(Locale.ROOT).trimEnd('.')
        if (rp == host || (host.endsWith(".$rp") && '.' in rp)) return rp
        throw PasskeyException("The relying party $rp does not belong to $host")
    }

    /** clientDataJSON in de vaste volgorde die browsers gebruiken (type, challenge, origin, crossOrigin). */
    fun clientData(type: String, challenge: String, origin: String): ByteArray {
        fun q(v: String) = "\"" + v.replace("\\", "\\\\").replace("\"", "\\\"") + "\""
        return "{\"type\":${q(type)},\"challenge\":${q(challenge)},\"origin\":${q(origin)},\"crossOrigin\":false}"
            .toByteArray(Charsets.UTF_8)
    }

    private fun flags(attested: Boolean, be: Boolean, bs: Boolean): Int =
        0x01 or 0x04 or (if (be) 0x08 else 0) or (if (bs) 0x10 else 0) or (if (attested) 0x40 else 0)

    // ------------------------------------------------------------------ registreren en aanmelden

    class Registration(
        val rpId: String,
        val rpName: String,
        val username: String,
        val userHandle: String,
        val credentialId: String,
        val privatePem: String,
        /** PublicKeyCredential als JSON (binaire velden base64url). */
        val responseJson: String,
    ) {
        fun fields(): Map<String, String> = linkedMapOf(
            USERNAME to username, CREDENTIAL_ID to credentialId, PRIVATE_KEY to privatePem, RELYING_PARTY to rpId,
            USER_HANDLE to userHandle, FLAG_BE to "1", FLAG_BS to "1",
        )
    }

    data class Stored(
        val entryUuid: java.util.UUID,
        val title: String,
        val rpId: String,
        val username: String,
        val credentialId: String,
        val userHandle: String,
        val privatePem: String,
        val be: Boolean = true,
        val bs: Boolean = true,
    )

    fun fromFields(entryUuid: java.util.UUID, title: String, fields: Map<String, String>): Stored? {
        val pem = fields[PRIVATE_KEY].orEmpty()
        val rp = fields[RELYING_PARTY].orEmpty()
        val cred = fields[GENERATED_USER_ID]?.takeIf { it.isNotEmpty() } ?: fields[CREDENTIAL_ID].orEmpty()
        if (pem.isEmpty() || rp.isEmpty() || cred.isEmpty()) return null
        fun flag(name: String) = fields[name]?.trim()?.lowercase(Locale.ROOT)?.let { it == "1" || it == "true" } ?: true
        return Stored(entryUuid, title, rp, fields[KPXC_USERNAME]?.takeIf { it.isNotEmpty() } ?: fields[USERNAME].orEmpty(),
            cred, fields[USER_HANDLE].orEmpty(), pem, flag(FLAG_BE), flag(FLAG_BS))
    }

    private fun normId(value: String): String = try { b64url(b64urlDecode(value)) } catch (_: Exception) { "" }

    /** De relying party uit een aanmaakverzoek (zonder het verzoek verder te controleren). */
    fun creationRpId(requestJson: String, host: String?): String? {
        val rp = JSONObject(requestJson).optJSONObject("rp")?.optString("id")?.takeIf { it.isNotBlank() }
        return rp?.lowercase(Locale.ROOT) ?: host
    }

    /** Staat een van de passkeys uit excludeCredentials al in de kluis? */
    fun excluded(requestJson: String, stored: List<Stored>): Boolean {
        val list = JSONObject(requestJson).optJSONArray("excludeCredentials") ?: return false
        val ids = (0 until list.length()).mapNotNull { list.optJSONObject(it)?.optString("id") }.map(::normId).toSet()
        return stored.any { normId(it.credentialId) in ids }
    }

    /**
     * Nieuwe passkey. [origin] = https-origin (browser) of android:apk-key-hash:… (app); [host] = het domein waaraan de
     * relying party moet voldoen (bij een app: de relying party zelf, na bevestiging). Met [clientDataHash] van de
     * browser wordt clientDataJSON niet zelf gemaakt.
     */
    fun register(requestJson: String, origin: String, host: String, clientDataHash: ByteArray?): Registration {
        val options = JSONObject(requestJson)
        val challenge = options.optString("challenge")
        if (clientDataHash == null && challenge.length < 16) throw PasskeyException("Invalid challenge")
        val user = options.optJSONObject("user") ?: JSONObject()
        val userId = try { b64urlDecode(user.optString("id")) } catch (_: Exception) { ByteArray(0) }
        if (userId.isEmpty() || userId.size > 64) throw PasskeyException("Invalid user id")
        val rp = options.optJSONObject("rp") ?: JSONObject()
        val rpId = checkRpId(rp.optString("id").takeIf { it.isNotBlank() }, host)
        val params = options.optJSONArray("pubKeyCredParams") ?: JSONArray()
        val algs = (0 until params.length()).mapNotNull { params.optJSONObject(it) }
            .filter { it.optString("type", "public-key") == "public-key" && it.has("alg") }.map { it.getInt("alg") }
        if (params.length() > 0 && algs.none { it == ES256 || it == EDDSA || it == RS256 }) throw PasskeyException("No supported algorithm")
        val key = newKey(algs)
        val credential = ByteArray(ID_BYTES).also { random.nextBytes(it) }

        val authData = ByteArrayOutputStream().apply {
            write(sha256(rpId.toByteArray(Charsets.UTF_8)))
            write(flags(attested = true, be = true, bs = true))
            write(ByteArray(4))
            write(ByteArray(16))
            write(credential.size shr 8); write(credential.size and 0xFF)
            write(credential)
            write(key.cose)
        }.toByteArray()
        val attestation = cbor(linkedMapOf("fmt" to "none", "attStmt" to linkedMapOf<String, Any>(), "authData" to authData))
        val clientJson = if (clientDataHash == null) b64url(clientData("webauthn.create", challenge, origin)) else "<placeholder>"
        val credProps = options.optJSONObject("extensions")?.optBoolean("credProps") == true
        val response = JSONObject()
            .put("id", b64url(credential))
            .put("rawId", b64url(credential))
            .put("type", "public-key")
            .put("authenticatorAttachment", "platform")
            .put("response", JSONObject()
                .put("clientDataJSON", clientJson)
                .put("attestationObject", b64url(attestation))
                .put("authenticatorData", b64url(authData))
                .put("publicKey", b64url(key.spki))
                .put("publicKeyAlgorithm", key.alg)
                .put("transports", JSONArray().put("internal").put("hybrid")))
            .put("clientExtensionResults", if (credProps) JSONObject().put("credProps", JSONObject().put("rk", true)) else JSONObject())
        val name = user.optString("name").ifBlank { user.optString("displayName") }
        return Registration(rpId, rp.optString("name").ifBlank { rpId }, name, b64url(userId), b64url(credential),
            key.privatePem, response.toString())
    }

    /** De relying party en de passkeys die bij een aanmeldverzoek passen. */
    fun matching(requestJson: String, host: String, stored: List<Stored>): Pair<String, List<Stored>> {
        val options = JSONObject(requestJson)
        val rpId = checkRpId(options.optString("rpId").takeIf { it.isNotBlank() }, host)
        val list = options.optJSONArray("allowCredentials") ?: JSONArray()
        val allowed = (0 until list.length()).mapNotNull { list.optJSONObject(it) }
            .filter { it.optString("type", "public-key") == "public-key" }.map { normId(it.optString("id")) }.toSet()
        val found = stored.filter { p ->
            p.rpId.equals(rpId, ignoreCase = true) &&
                (if (allowed.isEmpty()) p.userHandle.isNotEmpty() else normId(p.credentialId) in allowed)
        }
        return rpId to found
    }

    /** Aanmelden met een passkey: PublicKeyCredential als JSON. */
    fun assertion(requestJson: String, origin: String, rpId: String, passkey: Stored, clientDataHash: ByteArray?): String {
        val options = JSONObject(requestJson)
        val challenge = options.optString("challenge")
        if (clientDataHash == null && challenge.length < 16) throw PasskeyException("Invalid challenge")
        val authData = sha256(rpId.toByteArray(Charsets.UTF_8)) +
            byteArrayOf(flags(false, passkey.be, passkey.bs).toByte()) + ByteArray(4)
        val client = clientData("webauthn.get", challenge, origin)
        val digest = clientDataHash ?: sha256(client)
        val signature = sign(passkey.privatePem, authData + digest)
        val credential = b64url(b64urlDecode(passkey.credentialId))
        return JSONObject()
            .put("id", credential)
            .put("rawId", credential)
            .put("type", "public-key")
            .put("authenticatorAttachment", "platform")
            .put("response", JSONObject()
                .put("clientDataJSON", if (clientDataHash == null) b64url(client) else "<placeholder>")
                .put("authenticatorData", b64url(authData))
                .put("signature", b64url(signature))
                .put("userHandle", passkey.userHandle))
            .put("clientExtensionResults", JSONObject())
            .toString()
    }
}
