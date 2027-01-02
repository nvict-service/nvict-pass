package nl.nvict.pass.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.SecretApp
import nl.nvict.pass.data.T

/** Velden van een item kiezen om één keer te delen; de app NVict Secret maakt er een link van (zie [SecretApp]). */
@Composable
internal fun ShareOnceDialog(item: EntryItem, onClose: () -> Unit) {
    val context = LocalContext.current
    val parts = remember(item) {
        (listOf(
            Triple("username", T("Gebruikersnaam", "Username"), item.username),
            Triple("password", T("Wachtwoord", "Password"), item.password),
            Triple("url", T("Website", "Website"), item.url),
        ) + item.fields.map { Triple("field", it.name, it.value) } +
            Triple("notes", T("Notities", "Notes"), item.notes)).filter { it.third.isNotEmpty() }
    }
    val chosen = remember(item) { mutableStateListOf<Boolean>().apply { addAll(parts.map { it.first == "username" || it.first == "password" }) } }
    var code by remember { mutableStateOf("") }
    var failed by remember { mutableStateOf(false) }
    val selected = parts.filterIndexed { index, _ -> chosen[index] }.map { it.second to it.third }
    val fits = SecretApp.fits(selected)

    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(T("Eenmalig delen", "Share once")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                parts.forEachIndexed { index, part ->
                    Row(Modifier.fillMaxWidth().clickable { chosen[index] = !chosen[index] }, verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = chosen[index], onCheckedChange = { chosen[index] = it })
                        Text(part.second, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                OutlinedTextField(
                    value = code, onValueChange = { code = it.take(100) }, singleLine = true,
                    label = { Text(T("Extra code (mag leeg)", "Extra code (optional)")) },
                    modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
                )
                Text(
                    when {
                        failed -> T("NVict Secret is niet te openen.", "NVict Secret cannot be opened.")
                        selected.isEmpty() -> T("Kies minstens één veld.", "Choose at least one field.")
                        !fits -> T("Dit is te veel tekst voor één link. Kies minder velden.",
                            "This is too much text for one link. Choose fewer fields.")
                        else -> T("NVict Secret opent en maakt er meteen een link van.", "NVict Secret opens and turns it into a link at once.")
                    },
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 10.dp),
                )
            }
        },
        confirmButton = {
            TextButton(onClick = { if (SecretApp.send(context, item.title, selected, code.trim())) onClose() else failed = true }, enabled = fits) {
                Text(T("Delen", "Share"))
            }
        },
        dismissButton = { TextButton(onClick = onClose) { Text(T("Annuleren", "Cancel")) } },
    )
}
