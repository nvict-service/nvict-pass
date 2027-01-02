package nl.nvict.pass.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Qr
import nl.nvict.pass.data.T
import kotlin.math.floor

/** Heeft dit item iets om in een QR-code te zetten? */
internal fun hasQrData(item: EntryItem): Boolean =
    item.username.isNotEmpty() || item.password.isNotEmpty() || item.url.isNotEmpty() || item.notes.isNotEmpty() ||
        item.fields.any { it.value.isNotEmpty() }

/**
 * De gegevens van een item als QR-code, om met een andere telefoon te scannen. De gebruiker kiest welke velden erin
 * staan; met één veld bevat de code alleen de waarde (zie [Qr]). Schermopnames volgen de instelling van de app.
 */
@Composable
internal fun QrDialog(item: EntryItem, onClose: () -> Unit) {
    // sleutel, naam op het scherm, waarde
    val parts = remember(item) {
        (listOf(
            Triple("username", T("Gebruikersnaam", "Username"), item.username),
            Triple("password", T("Wachtwoord", "Password"), item.password),
            Triple("url", T("Website", "Website"), item.url),
        ) + item.fields.map { Triple("field", it.name, it.value) } +
            Triple("notes", T("Notities", "Notes"), item.notes)).filter { it.third.isNotEmpty() }
    }
    // Standaard gebruikersnaam en wachtwoord; heeft het item die niet, dan alles
    val chosen = remember(item) {
        val login = item.username.isNotEmpty() || item.password.isNotEmpty()
        mutableStateListOf<Boolean>().apply {
            addAll(parts.map { it.first == "username" || it.first == "password" || !login })
        }
    }
    val selected = parts.filterIndexed { index, _ -> chosen[index] }.map { it.second to it.third }
    val cells = remember(selected) { if (selected.isEmpty()) null else Qr.matrix(Qr.text(selected)) }
    val title = item.title.ifEmpty { T("(zonder titel)", "(untitled)") }

    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(T("QR-code van $title", "QR code of $title"), maxLines = 2, overflow = TextOverflow.Ellipsis) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                KeepScreenOnWhileShown()
                // Altijd zwart op wit, ook in een donker thema: zo leest elke camera de code
                Box(
                    Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(12.dp)).background(Color.White),
                    contentAlignment = Alignment.Center,
                ) {
                    if (cells != null) {
                        Canvas(Modifier.fillMaxSize()) {
                            val count = cells.size + 2 * Qr.QUIET_ZONE
                            // hele beeldpunten per blokje: scherpe randen
                            val cell = floor(size.minDimension / count).coerceAtLeast(1f)
                            val left = floor((size.width - cell * count) / 2f) + Qr.QUIET_ZONE * cell
                            val top = floor((size.height - cell * count) / 2f) + Qr.QUIET_ZONE * cell
                            for (y in cells.indices) {
                                val row = cells[y]
                                for (x in row.indices) {
                                    if (row[x]) {
                                        drawRect(
                                            color = Color.Black,
                                            topLeft = Offset(left + x * cell, top + y * cell),
                                            size = Size(cell, cell),
                                        )
                                    }
                                }
                            }
                        }
                    } else {
                        Text(
                            if (selected.isEmpty()) T("Kies minstens één veld.", "Choose at least one field.")
                            else T("Dit is te veel tekst voor één QR-code.\nKies minder velden.",
                                "This is too much text for one QR code.\nChoose fewer fields."),
                            color = Color(0xFF1A1A1A), textAlign = TextAlign.Center, modifier = Modifier.padding(16.dp),
                        )
                    }
                }
                Text(
                    T("In de QR-code", "In the QR code"),
                    style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary,
                    fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 14.dp),
                )
                parts.forEachIndexed { index, part ->
                    Row(
                        Modifier.fillMaxWidth().clickable { chosen[index] = !chosen[index] },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Checkbox(checked = chosen[index], onCheckedChange = { chosen[index] = it })
                        Text(part.second, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                Text(
                    T("Scan de code met de camera van een andere telefoon. Met één veld aangevinkt staat alleen die " +
                        "waarde in de code, klaar om te plakken.",
                        "Scan the code with the camera of another phone. With one field ticked the code holds only " +
                            "that value, ready to paste."),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 6.dp),
                )
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text(T("Sluiten", "Close")) } },
    )
}
