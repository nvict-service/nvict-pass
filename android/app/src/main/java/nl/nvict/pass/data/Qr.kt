package nl.nvict.pass.data

import com.google.zxing.EncodeHintType
import com.google.zxing.WriterException
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel
import com.google.zxing.qrcode.encoder.Encoder

/**
 * QR-code van de gegevens van een item, om met een andere telefoon te scannen.
 *
 * Dezelfde regels als op Windows (`nvict_pass/core/qr.py`; een test controleert dat de grens gelijk is):
 * één gekozen veld = alleen de waarde (meteen te kopiëren of te plakken), meer velden = per veld een regel
 * "Naam: waarde", en hooguit [MAX_BYTES] bytes: daarboven worden de blokjes te klein om van een scherm te scannen.
 */
object Qr {
    /** Grootste tekst (UTF-8) die nog in één goed te scannen code past. */
    const val MAX_BYTES = 900

    /** Witte rand rond de code, in blokjes (voorgeschreven door de QR-standaard). */
    const val QUIET_ZONE = 4

    /** De tekst voor in de code; [parts] = gekozen velden als naam en waarde, in de volgorde van het scherm. */
    fun text(parts: List<Pair<String, String>>): String {
        val filled = parts.filter { it.second.isNotEmpty() }
        if (filled.size == 1) return filled[0].second
        return filled.joinToString("\n") { "${it.first}: ${it.second}" }
    }

    fun fits(content: String): Boolean =
        content.isNotEmpty() && content.toByteArray(Charsets.UTF_8).size <= MAX_BYTES

    /** De blokjes van de code (true = donker), per rij en zonder witte rand; null als de tekst leeg of te lang is. */
    fun matrix(content: String): Array<BooleanArray>? {
        if (!fits(content)) return null
        // Alleen bij tekens buiten ASCII uitdrukkelijk UTF-8; gewone tekst blijft zo voor elke scanner leesbaar
        val hints: Map<EncodeHintType, Any>? =
            if (content.all { it.code < 128 }) null else mapOf(EncodeHintType.CHARACTER_SET to "UTF-8")
        return try {
            val cells = Encoder.encode(content, ErrorCorrectionLevel.M, hints).matrix
            Array(cells.height) { y -> BooleanArray(cells.width) { x -> cells.get(x, y).toInt() == 1 } }
        } catch (e: WriterException) {
            null
        }
    }
}
