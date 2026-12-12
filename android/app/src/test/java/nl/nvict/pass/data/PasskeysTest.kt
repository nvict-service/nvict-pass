package nl.nvict.pass.data

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.security.KeyFactory
import java.security.Signature
import java.security.spec.X509EncodedKeySpec
import java.util.UUID

class PasskeysTest {
    private val origin = "https://login.example.com"
    private val challenge = Passkeys.b64url(ByteArray(32) { it.toByte() })

    private fun createRequest(algs: List<Int> = listOf(Passkeys.ES256, Passkeys.RS256), rp: String = "example.com") = JSONObject()
        .put("challenge", challenge)
        .put("rp", JSONObject().put("id", rp).put("name", "Voorbeeld"))
        .put("user", JSONObject().put("id", Passkeys.b64url("gebruiker-1".toByteArray())).put("name", "neil@example.com"))
        .put("pubKeyCredParams", JSONArray().apply { algs.forEach { put(JSONObject().put("type", "public-key").put("alg", it)) } })
        .toString()

    private fun getRequest(rp: String = "example.com", allow: List<String> = emptyList()) = JSONObject()
        .put("challenge", challenge)
        .put("rpId", rp)
        .put("allowCredentials", JSONArray().apply { allow.forEach { put(JSONObject().put("type", "public-key").put("id", it)) } })
        .toString()

    private fun stored(reg: Passkeys.Registration): Passkeys.Stored =
        Passkeys.fromFields(UUID.randomUUID(), "Voorbeeld", reg.fields())!!

    private fun verify(alg: Int, publicKey: ByteArray, assertion: String, rpId: String) {
        val response = JSONObject(assertion).getJSONObject("response")
        val authData = Passkeys.b64urlDecode(response.getString("authenticatorData"))
        val client = Passkeys.b64urlDecode(response.getString("clientDataJSON"))
        val signature = Passkeys.b64urlDecode(response.getString("signature"))
        assertArrayEquals(Passkeys.sha256(rpId.toByteArray()), authData.copyOfRange(0, 32))
        val data = JSONObject(String(client))
        assertEquals("webauthn.get", data.getString("type"))
        assertEquals(challenge, data.getString("challenge"))
        assertEquals(origin, data.getString("origin"))
        val (keyAlg, sigAlg) = when (alg) {
            Passkeys.ES256 -> "EC" to "SHA256withECDSA"
            Passkeys.RS256 -> "RSA" to "SHA256withRSA"
            else -> "Ed25519" to "Ed25519"
        }
        val key = KeyFactory.getInstance(keyAlg).generatePublic(X509EncodedKeySpec(publicKey))
        val ok = Signature.getInstance(sigAlg).run { initVerify(key); update(authData + Passkeys.sha256(client)); verify(signature) }
        assertTrue("handtekening klopt niet", ok)
    }

    @Test
    fun registerAndSignInEs256() {
        val reg = Passkeys.register(createRequest(), origin, "login.example.com", null)
        assertEquals("example.com", reg.rpId)
        assertEquals("neil@example.com", reg.username)
        val response = JSONObject(reg.responseJson).getJSONObject("response")
        assertEquals(Passkeys.ES256, response.getInt("publicKeyAlgorithm"))
        val created = JSONObject(String(Passkeys.b64urlDecode(response.getString("clientDataJSON"))))
        assertEquals("webauthn.create", created.getString("type"))

        val p = stored(reg)
        val (rpId, found) = Passkeys.matching(getRequest(allow = listOf(reg.credentialId)), "login.example.com", listOf(p))
        assertEquals("example.com", rpId)
        assertEquals(1, found.size)
        val assertion = Passkeys.assertion(getRequest(), origin, rpId, p, null)
        verify(Passkeys.ES256, Passkeys.b64urlDecode(response.getString("publicKey")), assertion, rpId)
        assertEquals(reg.userHandle, JSONObject(assertion).getJSONObject("response").getString("userHandle"))
    }

    @Test
    fun registerAndSignInRsa() {
        val reg = Passkeys.register(createRequest(listOf(Passkeys.RS256)), origin, "login.example.com", null)
        val response = JSONObject(reg.responseJson).getJSONObject("response")
        assertEquals(Passkeys.RS256, response.getInt("publicKeyAlgorithm"))
        val assertion = Passkeys.assertion(getRequest(), origin, "example.com", stored(reg), null)
        verify(Passkeys.RS256, Passkeys.b64urlDecode(response.getString("publicKey")), assertion, "example.com")
    }

    @Test
    fun browserHashGivesPlaceholder() {
        val hash = ByteArray(32) { 7 }
        val reg = Passkeys.register(createRequest(), origin, "login.example.com", hash)
        assertEquals("<placeholder>", JSONObject(reg.responseJson).getJSONObject("response").getString("clientDataJSON"))
        val assertion = JSONObject(Passkeys.assertion(getRequest(), origin, "example.com", stored(reg), hash))
        assertEquals("<placeholder>", assertion.getJSONObject("response").getString("clientDataJSON"))
    }

    @Test
    fun relyingPartyMustBelongToTheSite() {
        assertEquals("example.com", Passkeys.checkRpId("example.com", "login.example.com"))
        assertEquals("login.example.com", Passkeys.checkRpId(null, "login.example.com"))
        for (bad in listOf("other.com", "com", "ample.com", "deep.login.example.com")) {
            try {
                Passkeys.checkRpId(bad, "login.example.com")
                fail("$bad zou geweigerd moeten worden")
            } catch (_: Passkeys.PasskeyException) {
            }
        }
        try {
            Passkeys.effectiveDomain("http://example.com")
            fail("http zou geweigerd moeten worden")
        } catch (_: Passkeys.PasskeyException) {
        }
        assertEquals("example.com", Passkeys.effectiveDomain("https://Example.com/"))
    }

    @Test
    fun storedLikeKeePassXc() {
        val reg = Passkeys.register(createRequest(), origin, "login.example.com", null)
        val fields = reg.fields()
        assertEquals(setOf(Passkeys.USERNAME, Passkeys.CREDENTIAL_ID, Passkeys.PRIVATE_KEY, Passkeys.RELYING_PARTY,
            Passkeys.USER_HANDLE, Passkeys.FLAG_BE, Passkeys.FLAG_BS), fields.keys)
        assertTrue(fields.getValue(Passkeys.PRIVATE_KEY).startsWith("-----BEGIN PRIVATE KEY-----"))
        assertTrue(fields.keys.all(Passkeys::isPasskeyField))
        assertFalse(Passkeys.isPasskeyField("Pincode"))
        assertNull(Passkeys.fromFields(UUID.randomUUID(), "x", mapOf(Passkeys.USERNAME to "a")))
        // Een passkey die al bestaat wordt herkend (excludeCredentials)
        val exclude = JSONObject(createRequest()).put("excludeCredentials",
            JSONArray().put(JSONObject().put("type", "public-key").put("id", reg.credentialId))).toString()
        assertTrue(Passkeys.excluded(exclude, listOf(stored(reg))))
        assertFalse(Passkeys.excluded(createRequest(), listOf(stored(reg))))
        // Zonder allowCredentials: alleen passkeys met een user handle (discoverable)
        val (_, found) = Passkeys.matching(getRequest(), "example.com", listOf(stored(reg)))
        assertEquals(1, found.size)
        val (_, none) = Passkeys.matching(getRequest(rp = "example.com"), "example.com",
            listOf(stored(reg).copy(rpId = "other.com")))
        assertTrue(none.isEmpty())
    }
}
