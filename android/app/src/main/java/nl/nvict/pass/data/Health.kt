package nl.nvict.pass.data

import java.time.Duration
import java.time.Instant

/** Wachtwoordcontrole: zwakke, dubbel gebruikte, oude en verlopen wachtwoorden (zelfde regels als op Windows). */
object Health {
    const val OLD_DAYS = 365L
    const val EXPIRING_DAYS = 14L

    data class Result(
        val weak: List<EntryItem> = emptyList(),
        val reused: List<List<EntryItem>> = emptyList(),
        val old: List<EntryItem> = emptyList(),
        val expired: List<EntryItem> = emptyList(),
        val expiring: List<EntryItem> = emptyList(),
    ) {
        val problems: Int get() = weak.size + reused.sumOf { it.size } + old.size + expired.size + expiring.size
    }

    enum class Expiry { NONE, EXPIRING, EXPIRED }

    fun expiry(entry: EntryItem, now: Instant = Instant.now()): Expiry {
        val at = entry.expires ?: return Expiry.NONE
        return when {
            !at.isAfter(now) -> Expiry.EXPIRED
            !at.isAfter(now.plus(Duration.ofDays(EXPIRING_DAYS))) -> Expiry.EXPIRING
            else -> Expiry.NONE
        }
    }

    fun check(entries: List<EntryItem>, now: Instant = Instant.now()): Result {
        val weak = mutableListOf<EntryItem>()
        val old = mutableListOf<EntryItem>()
        val expired = mutableListOf<EntryItem>()
        val expiring = mutableListOf<EntryItem>()
        val byPassword = LinkedHashMap<String, MutableList<EntryItem>>()
        val oldBefore = now.minus(Duration.ofDays(OLD_DAYS))
        for (e in entries) {
            when (expiry(e, now)) {
                Expiry.EXPIRED -> expired += e
                Expiry.EXPIRING -> expiring += e
                Expiry.NONE -> {}
            }
            if (e.password.isEmpty()) continue
            byPassword.getOrPut(e.password) { mutableListOf() } += e
            if (Strength.score(e.password) <= 1) weak += e
            if (e.passwordChanged?.isBefore(oldBefore) == true) old += e
        }
        val reused = byPassword.values.filter { it.size > 1 }
            .sortedWith(compareBy<List<EntryItem>>({ -it.size }, { it.first().title.lowercase() }))
        return Result(weak, reused, old, expired, expiring)
    }
}
