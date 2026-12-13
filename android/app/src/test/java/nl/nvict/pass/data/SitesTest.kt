package nl.nvict.pass.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SitesTest {
    @Test
    fun sameSite() {
        assertTrue(Sites.sameSite("bank.nl", "bank.nl"))
        assertTrue(Sites.sameSite("bank.nl", "login.bank.nl"))
        assertTrue(Sites.sameSite("login.bank.nl", "bank.nl"))
        assertFalse(Sites.sameSite("evilbank.nl", "bank.nl"))
        assertFalse(Sites.sameSite("bank.nl.evil.com", "bank.nl"))
        assertFalse(Sites.sameSite("nl", "bank.nl"))
        assertFalse(Sites.sameSite("", "bank.nl"))
    }

    @Test
    fun sharedDomainsOnlyMatchExactly() {
        assertTrue(Sites.sameSite("mijn.github.io", "mijn.github.io"))
        assertFalse(Sites.sameSite("mijn.github.io", "ander.github.io"))
        assertFalse(Sites.sameSite("github.io", "ander.github.io"))
        assertFalse(Sites.sameSite("ander.github.io", "github.io"))
        assertFalse(Sites.sameSite("co.uk", "winkel.co.uk"))
        assertFalse(Sites.sameSite("synology.me", "nas.synology.me"))
        assertFalse(Sites.sameSite("168.1.10", "192.168.1.10"))
        assertTrue(Sites.sameSite("192.168.1.10", "192.168.1.10"))
    }

    @Test
    fun hostOf() {
        assertEquals("bank.nl", Sites.hostOf("https://WWW.Bank.nl:8443/x?y"))
        assertEquals("bank.nl", Sites.hostOf("bank.nl/login"))
        assertEquals("bank.nl", Sites.hostOf("https://gebruiker:pw@bank.nl"))
        assertEquals("", Sites.hostOf("androidapp://nl.bank"))
        assertEquals("", Sites.hostOf(""))
    }

    @Test
    fun trustedBrowserList() {
        val list = """{"apps":[{"type":"android","info":{"package_name":"com.voorbeeld.browser","signatures":[
            {"build":"release","cert_fingerprint_sha256":"F0:FD:6C:5B:41:0F:25:CB:25:C3:B5:33:46:C8:97:2F:AE:30:F8:EE:74:11:DF:91:04:80:AD:6B:2D:60:DB:83"}]}},
            {"type":"web","info":{"package_name":"x"}}]}"""
        val known = Browsers.parse(listOf(list, "geen json"))
        assertEquals(setOf("com.voorbeeld.browser"), known.keys)
        assertEquals(setOf("f0fd6c5b410f25cb25c3b53346c8972fae30f8ee7411df910480ad6b2d60db83"), known["com.voorbeeld.browser"])
    }
}
