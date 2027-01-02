package nl.nvict.pass.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import nl.nvict.pass.data.Appearance
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Health
import nl.nvict.pass.data.Look
import nl.nvict.pass.data.T
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID

/** Kleuren voor groepen (gelijk aan Windows). */
val GROUP_COLORS = listOf("#10a2dd", "#8559a5", "#23884c", "#d2690a", "#d13438", "#00897b", "#3f51b5", "#c2185b", "#5f6b7a")

internal fun parseColor(hex: String): Color? = try {
    Color(android.graphics.Color.parseColor(hex))
} catch (_: Exception) {
    null
}

private val DAY = DateTimeFormatter.ofPattern("dd-MM-yyyy")
private val DAY_TIME = DateTimeFormatter.ofPattern("dd-MM-yyyy HH:mm")

internal fun formatDay(at: Instant): String = DAY.format(at.atZone(ZoneId.systemDefault()))
internal fun formatDayTime(at: Instant): String = DAY_TIME.format(at.atZone(ZoneId.systemDefault()))

/** Wachtwoord met gekleurde cijfers en tekens (0/O en l/1 niet te verwarren); in een vaste letterbreedte tonen. */
@Composable
internal fun readablePassword(text: String): AnnotatedString {
    val digit = MaterialTheme.colorScheme.primary
    val symbol = NVictColors.Warning
    return buildAnnotatedString {
        text.forEach { c ->
            when {
                c.isDigit() -> withStyle(SpanStyle(color = digit)) { append(c) }
                !c.isLetter() -> withStyle(SpanStyle(color = symbol)) { append(c) }
                else -> append(c)
            }
        }
    }
}

/** Volgorde in de lijst: vastgezette items eerst (als dat aan staat), dan volgens de gekozen sortering. */
internal fun ordered(entries: List<EntryItem>, look: Appearance, usedAt: Map<String, Long>): List<EntryItem> {
    val byName = entries.sortedBy { it.title.lowercase(Locale.ROOT) }
    val sorted = when (look.sort) {
        "modified" -> byName.sortedByDescending { it.modified ?: Instant.EPOCH }
        "used" -> byName.sortedByDescending { usedAt[it.uuid.toString()] ?: 0L }
        "created" -> byName.sortedByDescending { it.created ?: Instant.EPOCH }
        else -> byName
    }
    return if (look.favoritesTop) sorted.filter { it.favorite } + sorted.filterNot { it.favorite } else sorted
}

@Composable
internal fun SortDialog(current: String, onClose: () -> Unit) {
    val options = listOf(
        "name" to T("Op naam", "By name"), "modified" to T("Laatst gewijzigd", "Last modified"),
        "used" to T("Laatst gebruikt", "Last used"), "created" to T("Nieuwste eerst", "Newest first"),
    )
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(T("Sorteren", "Sort")) },
        text = {
            Column {
                options.forEach { (key, label) ->
                    Row(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp))
                            .clickable { Look.update { copy(sort = key) }; onClose() },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(selected = key == current, onClick = { Look.update { copy(sort = key) }; onClose() })
                        Text(label)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text(T("Sluiten", "Close")) } },
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun GroupColorDialog(current: String, onPick: (String) -> Unit, onClose: () -> Unit) {
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(T("Kleur van de groep", "Group colour")) },
        text = {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                GROUP_COLORS.forEach { hex ->
                    val color = parseColor(hex) ?: return@forEach
                    Box(
                        Modifier.size(42.dp).clip(CircleShape).background(color)
                            .then(if (hex == current) Modifier.border(3.dp, MaterialTheme.colorScheme.onSurface, CircleShape) else Modifier)
                            .clickable { onPick(hex) },
                        contentAlignment = Alignment.Center,
                    ) {
                        if (hex == current) Icon(Icons.Default.Check, null, tint = Color.White)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { onPick("") }) { Text(T("Geen kleur", "No colour")) } },
        dismissButton = { TextButton(onClick = onClose) { Text(T("Annuleren", "Cancel")) } },
    )
}

// ------------------------------------------------------------------ wachtwoordcontrole

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun HealthScreen(vm: MainViewModel, state: UiState) {
    val result = remember(state.entries) { Health.check(state.entries) }
    BackHandler { vm.showEntries() }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(T("Wachtwoordcontrole", "Password check")) },
                navigationIcon = { IconButton(onClick = vm::showEntries) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
            )
        },
    ) { padding ->
        LazyColumn(
            Modifier.padding(padding).fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            item {
                Text(
                    if (result.problems == 0) T("✓ Alles in orde: geen zwakke, dubbele, oude of verlopen wachtwoorden.",
                        "✓ All good: no weak, reused, old or expired passwords.")
                    else T("Alles wordt op dit toestel gecontroleerd; er gaat niets naar internet. Tik op een item om het te openen.",
                        "Everything is checked on this device; nothing goes to the internet. Tap an item to open it."),
                    color = if (result.problems == 0) NVictColors.Success else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            fun section(title: String, hint: String, list: List<EntryItem>) {
                if (list.isEmpty()) return
                item(key = "h$title") { SectionTitle("$title (${list.size}) — $hint") }
                items(list, key = { "$title${it.uuid}" }) { e -> HealthRow(e) { vm.showDetail(e.uuid) } }
            }
            section(T("Verlopen", "Expired"), T("de vervaldatum is voorbij", "the expiry date has passed"), result.expired)
            section(T("Verloopt binnenkort", "Expiring soon"), T("binnen 14 dagen", "within 14 days"), result.expiring)
            section(T("Zwak", "Weak"), T("makkelijk te raden", "easy to guess"), result.weak)
            section(T("Ouder dan een jaar", "Older than a year"), T("al lang niet gewijzigd", "not changed for a long time"), result.old)
            if (result.reused.isNotEmpty()) {
                item(key = "reused") {
                    SectionTitle(T("Dubbel gebruikt (${result.reused.sumOf { it.size }}) — hetzelfde wachtwoord op meer plekken",
                        "Reused (${result.reused.sumOf { it.size }}) — the same password in more places"))
                }
                result.reused.forEachIndexed { number, group ->
                    item(key = "reused$number") {
                        Text(T("Wachtwoord ${number + 1}: ${group.size} items", "Password ${number + 1}: ${group.size} items"),
                            style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    items(group, key = { "r$number${it.uuid}" }) { e -> HealthRow(e) { vm.showDetail(e.uuid) } }
                }
            }
        }
    }
}

@Composable
private fun HealthRow(e: EntryItem, onClick: () -> Unit) {
    Card(
        Modifier.fillMaxWidth().clickable(onClick = onClick),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
        shape = RoundedCornerShape(12.dp),
    ) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            EntryIcon(e, 34)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(e.title.ifBlank { T("(zonder titel)", "(untitled)") }, fontWeight = FontWeight.SemiBold, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
                val sub = listOfNotNull(e.username.takeIf { it.isNotBlank() }, e.expires?.let { T("verloopt ", "expires ") + formatDay(it) })
                if (sub.isNotEmpty()) Text(sub.joinToString("  ·  "), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

// ------------------------------------------------------------------ geschiedenis

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun HistoryScreen(vm: MainViewModel, state: UiState, uuid: UUID) {
    val item = state.entries.firstOrNull { it.uuid == uuid }
    var show by remember { mutableStateOf(false) }
    var confirm by remember { mutableStateOf<Int?>(null) }
    val readable = LocalAppearance.current.readable
    BackHandler { vm.showDetail(uuid) }
    if (show) KeepScreenOnWhileShown()
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(T("Geschiedenis", "History") + (item?.let { " · ${it.title}" } ?: ""), maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = { IconButton(onClick = { vm.showDetail(uuid) }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
                actions = {
                    IconButton(onClick = { show = !show }) {
                        Icon(if (show) Icons.Default.VisibilityOff else Icons.Default.Visibility, T("Wachtwoorden tonen", "Show passwords"))
                    }
                },
            )
        },
    ) { padding ->
        LazyColumn(
            Modifier.padding(padding).fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            item {
                Text(T("Elke wijziging bewaart de vorige versie. Terugzetten maakt van een oude versie weer de huidige; de huidige versie komt dan zelf in de geschiedenis.",
                    "Every change keeps the previous version. Restoring makes an old version current again; the current version then goes into the history itself."),
                    color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
            }
            if (state.history.isEmpty()) item { Text(T("Geen eerdere versies.", "No earlier versions.")) }
            items(state.history, key = { it.index }) { v ->
                Card(
                    Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                    shape = RoundedCornerShape(12.dp),
                ) {
                    Column(Modifier.padding(14.dp)) {
                        Text(v.modified?.let(::formatDayTime) ?: "", style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary)
                        Text(v.title.ifBlank { T("(zonder titel)", "(untitled)") }, fontWeight = FontWeight.SemiBold)
                        if (v.username.isNotBlank()) Text(v.username)
                        if (v.password.isNotEmpty()) {
                            Text(
                                if (!show) AnnotatedString("•".repeat(v.password.length.coerceIn(8, 16)))
                                else if (readable) readablePassword(v.password) else AnnotatedString(v.password),
                                fontFamily = FontFamily.Monospace,
                            )
                        }
                        if (v.url.isNotBlank()) Text(v.url, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1,
                            overflow = TextOverflow.Ellipsis)
                        TextButton(onClick = { confirm = v.index }, enabled = !state.busy) { Text(T("Deze versie terugzetten", "Restore this version")) }
                    }
                }
            }
        }
    }
    confirm?.let { index ->
        val when_ = state.history.getOrNull(index)?.modified?.let(::formatDayTime) ?: ""
        AlertDialog(
            onDismissRequest = { confirm = null },
            title = { Text(T("Terugzetten?", "Restore?")) },
            text = { Text(T("De versie van $when_ terugzetten?", "Restore the version of $when_?")) },
            confirmButton = { TextButton(onClick = { confirm = null; vm.restoreVersion(uuid, index) }) { Text(T("Terugzetten", "Restore")) } },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
}
