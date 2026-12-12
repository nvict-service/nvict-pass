package nl.nvict.pass.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Wallpaper
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import nl.nvict.pass.data.Appearance
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Look
import nl.nvict.pass.data.T
import java.util.UUID

private class Choice(val key: String, val label: String, val hint: String = "")

private val THEMES get() = listOf(
    Choice("system", T("Zoals het toestel", "Like the device")),
    Choice("light", T("Licht", "Light")),
    Choice("dark", T("Donker", "Dark")),
    Choice("black", T("Echt zwart", "True black"), T("Donker met een zwarte achtergrond; zuinig op OLED-schermen", "Dark with a black background; saves power on OLED screens")),
)
private val DENSITIES get() = listOf(
    Choice("compact", T("Compact", "Compact"), T("Meer items tegelijk in beeld", "More items on screen at once")),
    Choice("normal", T("Normaal", "Normal")),
    Choice("comfortable", T("Ruim", "Spacious"), T("Grotere pictogrammen en meer ruimte", "Larger icons and more space")),
)
private val TEXT_SIZES get() = listOf(
    Choice("small", T("Klein", "Small")),
    Choice("normal", T("Normaal", "Normal")),
    Choice("large", T("Groot", "Large")),
    Choice("xlarge", T("Extra groot", "Extra large")),
)
private val DETAILS get() = listOf(
    Choice("both", T("Gebruikersnaam en website", "Username and website")),
    Choice("username", T("Alleen gebruikersnaam", "Username only")),
    Choice("website", T("Alleen website", "Website only")),
    Choice("none", T("Niets, alleen de titel", "Nothing, title only")),
)
private val ICON_STYLES get() = listOf(
    Choice("letter", T("Gekleurd rondje met letter", "Coloured circle with letter")),
    Choice("keepass", T("Pictogram", "Icon"),
        T("Eenvoudige pictogrammen in de accentkleur; kiezen bij Bewerken", "Simple icons in the accent colour; choose when editing")),
)

/** Instellingen › Uiterlijk: alles per toestel, meteen zichtbaar. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun AppearanceSection() {
    val look by Look.state.collectAsState()
    var dialog by remember { mutableStateOf<String?>(null) }

    SectionTitle(T("Uiterlijk", "Appearance"))
    LookPreview(look)

    ChoiceRow(T("Thema", "Theme"), THEMES, look.theme) { dialog = "theme" }

    Text(T("Accentkleur", "Accent colour"), modifier = Modifier.padding(top = 6.dp))
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        ACCENTS.forEach { accent ->
            Swatch(look.accent == accent.key, accent.label, Brush.linearGradient(listOf(accent.light, accent.dark))) {
                Look.update { copy(accent = accent.key) }
            }
        }
        if (dynamicColorAvailable) {
            Swatch(look.accent == "dynamic", T("Kleuren van je achtergrond", "Colours from your wallpaper"),
                Brush.sweepGradient(listOf(Color(0xFFE57373), Color(0xFFFFD54F), Color(0xFF81C784), Color(0xFF64B5F6), Color(0xFFBA68C8), Color(0xFFE57373))),
                icon = { Icon(Icons.Default.Wallpaper, null, tint = Color.White, modifier = Modifier.size(18.dp)) },
            ) { Look.update { copy(accent = "dynamic") } }
        }
    }
    Text(
        (ACCENTS.firstOrNull { it.key == look.accent }?.label
            ?: if (look.accent == "dynamic") T("Kleuren van je achtergrond", "Colours from your wallpaper") else ACCENTS.first().label),
        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
    )

    ChoiceRow(T("Tekstgrootte", "Text size"), TEXT_SIZES, look.textSize) { dialog = "text" }
    ChoiceRow(T("Lijst", "List"), DENSITIES, look.density) { dialog = "density" }
    ChoiceRow(T("Onder de titel", "Below the title"), DETAILS, look.details) { dialog = "details" }
    ChoiceRow(T("Pictogrammen", "Icons"), ICON_STYLES, look.icons) { dialog = "icons" }
    SwitchRow(T("Vastgezette items (★) bovenaan", "Pinned items (★) at the top"), look.favoritesTop) {
        Look.update { copy(favoritesTop = it) }
    }
    SwitchRow(T("Wachtwoord leesbaar tonen", "Show passwords readably"), look.readable,
        T("Cijfers en tekens gekleurd, vaste letterbreedte (0/O en l/1 niet te verwarren)",
            "Digits and symbols coloured, fixed width (0/O and l/1 not confused)")) {
        Look.update { copy(readable = it) }
    }

    when (dialog) {
        "theme" -> ChoiceDialog(T("Thema", "Theme"), THEMES, look.theme, { dialog = null }) { v -> Look.update { copy(theme = v) } }
        "text" -> ChoiceDialog(T("Tekstgrootte", "Text size"), TEXT_SIZES, look.textSize, { dialog = null }) { v -> Look.update { copy(textSize = v) } }
        "density" -> ChoiceDialog(T("Lijst", "List"), DENSITIES, look.density, { dialog = null }) { v -> Look.update { copy(density = v) } }
        "details" -> ChoiceDialog(T("Onder de titel", "Below the title"), DETAILS, look.details, { dialog = null }) { v -> Look.update { copy(details = v) } }
        "icons" -> ChoiceDialog(T("Pictogrammen", "Icons"), ICON_STYLES, look.icons, { dialog = null }) { v -> Look.update { copy(icons = v) } }
    }
}

/** Voorbeeld van een item in de lijst met de huidige keuzes. */
@Composable
private fun LookPreview(look: Appearance) {
    val sample = EntryItem(UUID(0, 1), T("Voorbeeldbank", "Sample bank"), "neil@voorbeeld.nl", "x", "https://www.voorbeeld.nl", icon = 37)
    val sub = when (look.details) {
        "username" -> sample.username
        "website" -> hostOf(sample.url)
        "none" -> ""
        else -> sample.username + "  ·  " + hostOf(sample.url)
    }
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
        shape = RoundedCornerShape(14.dp),
    ) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            EntryIcon(sample, when (look.density) { "compact" -> 32; "comfortable" -> 50; else -> 42 })
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text(sample.title, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyLarge)
                if (sub.isNotEmpty()) Text(sub, style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Box(Modifier.clip(RoundedCornerShape(8.dp)).background(MaterialTheme.colorScheme.primary).padding(horizontal = 10.dp, vertical = 4.dp)) {
                Text(T("Knop", "Button"), color = MaterialTheme.colorScheme.onPrimary, style = MaterialTheme.typography.labelMedium)
            }
        }
    }
}

@Composable
private fun Swatch(selected: Boolean, label: String, brush: Brush, icon: (@Composable () -> Unit)? = null, onClick: () -> Unit) {
    Box(
        Modifier.size(42.dp).clip(CircleShape).background(brush)
            .then(if (selected) Modifier.border(3.dp, MaterialTheme.colorScheme.onSurface, CircleShape) else Modifier)
            .clickable(onClickLabel = label, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        if (selected) Icon(Icons.Default.Check, label, tint = Color.White) else icon?.invoke()
    }
}

@Composable
private fun SwitchRow(title: String, checked: Boolean, hint: String = "", onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable { onChange(!checked) }.padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(title)
            if (hint.isNotEmpty()) Text(hint, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Switch(checked = checked, onCheckedChange = onChange)
    }
}

@Composable
private fun ChoiceRow(title: String, choices: List<Choice>, current: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable(onClick = onClick).padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(title, modifier = Modifier.weight(1f))
        Text(choices.firstOrNull { it.key == current }?.label ?: choices.first().label,
            color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun ChoiceDialog(title: String, choices: List<Choice>, current: String, onClose: () -> Unit, onPick: (String) -> Unit) {
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(title) },
        text = {
            Column {
                choices.forEach { choice ->
                    Row(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp))
                            .clickable { onPick(choice.key); onClose() }.padding(vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        RadioButton(selected = choice.key == current, onClick = { onPick(choice.key); onClose() })
                        Column {
                            Text(choice.label)
                            if (choice.hint.isNotEmpty()) Text(choice.hint, style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text(T("Sluiten", "Close")) } },
    )
}
