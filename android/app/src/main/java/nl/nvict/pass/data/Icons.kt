package nl.nvict.pass.data

import nl.nvict.pass.ui.ICONS

/** Opslaan en lezen van pictogrammen; dezelfde regels als `nvict_pass/core/icons.py`. */
object IconStore {
    const val ICON_KEY = "NVictPass.Icon"
    const val KEEPASS_COUNT = 69
    const val FOLDER = 48

    fun indexOf(name: String): Int? = ICONS.indexOfFirst { it.name == name }.takeIf { it >= 0 }

    /** Welk pictogram een item of groep toont: het extra pictogram als dat bekend is, anders het KeePass-nummer. */
    fun resolve(iconId: Int, name: String?): Int {
        if (!name.isNullOrEmpty()) indexOf(name)?.let { return it }
        return if (iconId in 0 until KEEPASS_COUNT) iconId else 0
    }

    /** (IconID, naam voor CustomData of null) om een gekozen pictogram op te slaan. */
    fun storage(index: Int): Pair<Int, String?> {
        if (index !in ICONS.indices) return 0 to null
        return if (index < KEEPASS_COUNT) index to null else ICONS[index].fallback to ICONS[index].name
    }

    /** Volgorde in de kiezer: eerst de veelgebruikte extra pictogrammen, dan die van KeePass. */
    val pickerOrder: List<Int> get() = (KEEPASS_COUNT until ICONS.size).toList() + (0 until KEEPASS_COUNT).toList()
}
