package nl.nvict.pass.data

import com.google.zxing.qrcode.decoder.Decoder
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** QR-code van een item (zelfde gevallen als de Windows-tests), hier ook echt teruggelezen. */
class QrTest {
    private fun read(content: String): String = Decoder().decode(Qr.matrix(content)!!).text

    @Test
    fun oneFieldIsOnlyTheValue() {
        assertEquals("Geheim-47", Qr.text(listOf("Wachtwoord" to "Geheim-47")))
        assertEquals("Geheim-47", Qr.text(listOf("Gebruikersnaam" to "", "Wachtwoord" to "Geheim-47")))
    }

    @Test
    fun moreFieldsGetALineEach() {
        assertEquals(
            "Gebruikersnaam: voorbeeld@example.com\nWachtwoord: Geheim-47",
            Qr.text(listOf("Gebruikersnaam" to "voorbeeld@example.com", "Wachtwoord" to "Geheim-47", "Website" to "")),
        )
        assertEquals("", Qr.text(emptyList()))
    }

    @Test
    fun matrixIsASquareCodeThatReadsBack() {
        val content = "Gebruikersnaam: voorbeeld@example.com\nWachtwoord: Geheim-47"
        val cells = Qr.matrix(content)!!
        assertTrue(cells.all { it.size == cells.size })
        assertEquals(0, (cells.size - 17) % 4)
        assertEquals(content, read(content))
    }

    @Test
    fun otherCharactersReadBack() {
        val content = "Wachtwoord: café-€-密码"
        assertEquals(content, read(content))
    }

    @Test
    fun emptyOrTooLongGivesNoCode() {
        assertNull(Qr.matrix(""))
        assertNotNull(Qr.matrix("a".repeat(Qr.MAX_BYTES)))
        assertNull(Qr.matrix("a".repeat(Qr.MAX_BYTES + 1)))
        assertNull(Qr.matrix("é".repeat(Qr.MAX_BYTES / 2 + 1)))   // de grens telt bytes, niet tekens
    }
}
