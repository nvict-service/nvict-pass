package nl.nvict.pass.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/** Hoe de app eruitziet; per toestel, niet in de database. Dezelfde keuzes als op Windows. */
data class Appearance(
    /** system / light / dark / black (echt zwart, zuinig op OLED-schermen) */
    val theme: String = "system",
    /** blue / purple / green / orange / red / graphite / dynamic (kleuren van de achtergrond, Android 12+) */
    val accent: String = "blue",
    /** compact / normal / comfortable */
    val density: String = "normal",
    /** small / normal / large / xlarge */
    val textSize: String = "normal",
    /** Wat onder de titel in de lijst staat: username / website / both / none */
    val details: String = "both",
    /** letter (gekleurd rondje) / keepass (eenvoudig pictogram, kiezen bij Bewerken) */
    val icons: String = "letter",
    /** name / modified / used / created */
    val sort: String = "name",
    /** Vastgezette items bovenaan. */
    val favoritesTop: Boolean = true,
    /** Wachtwoord met gekleurde cijfers en tekens in een vaste letterbreedte. */
    val readable: Boolean = true,
    /** Schermafbeeldingen en schermopnames toestaan (standaard geblokkeerd, ook geen voorbeeld bij recente apps). */
    val allowScreenshots: Boolean = false,
    /** Scherm aan houden zolang er een wachtwoord getoond wordt. */
    val keepScreenOn: Boolean = true,
    /** Knop om de gegevens van een item als QR-code te tonen, voor een andere telefoon (standaard uit). */
    val qrCodes: Boolean = false,
) {
    val fontScale: Float get() = when (textSize) {
        "small" -> 0.9f
        "large" -> 1.15f
        "xlarge" -> 1.3f
        else -> 1f
    }
}

/** De gekozen weergave voor het hele proces (hoofdscherm én invulscherm). */
object Look {
    private val _state = MutableStateFlow(Appearance())
    val state: StateFlow<Appearance> = _state
    private var prefs: Prefs? = null

    fun init(p: Prefs) {
        prefs = p
        _state.value = p.appearance
    }

    fun update(change: Appearance.() -> Appearance) {
        val value = _state.value.change()
        _state.value = value
        prefs?.appearance = value
    }
}
