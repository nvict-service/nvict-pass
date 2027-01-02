package nl.nvict.pass.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Key
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import nl.nvict.pass.data.MergePreview
import nl.nvict.pass.data.T

/** De vensters bij "Samenvoegen met ander bestand": het wachtwoord van dat bestand (alleen als het anders is) en het overzicht. */
@Composable
internal fun MergeDialogs(vm: MainViewModel, merge: MergeState) {
    val preview = merge.preview
    if (preview != null) PreviewDialog(vm, merge.name, preview) else if (merge.askKey) KeyDialog(vm, merge)
}

@Composable
private fun PreviewDialog(vm: MainViewModel, name: String, preview: MergePreview) {
    val untitled = T("(zonder titel)", "(untitled)")
    val sections = listOf(
        T("Nieuw in deze database", "New in this database") to preview.added,
        T("Nieuwere versie", "Newer version") to preview.changed,
        T("Verwijderd in het andere bestand", "Deleted in the other file") to preview.removed,
        T("Nieuwe groepen", "New groups") to preview.groups,
    ).filter { it.second.isNotEmpty() }
    AlertDialog(
        onDismissRequest = vm::cancelMerge,
        title = { Text(T("Samenvoegen", "Merge")) },
        text = {
            LazyColumn(Modifier.heightIn(max = 420.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                item { Text(name, fontWeight = FontWeight.SemiBold) }
                if (!preview.sameDatabase) item {
                    Text(T("Dit is geen kopie van deze database, maar een andere database. De items eruit komen erbij.",
                        "This is not a copy of this database but a different one. Its items will be added."),
                        color = MaterialTheme.colorScheme.error)
                }
                if (preview.isEmpty) item {
                    Text(T("Alles uit dit bestand staat al in deze database. Alleen eerdere versies van items kunnen nog in de geschiedenis bijkomen.",
                        "Everything in this file is already in this database. Only earlier versions of items may still be added to the history."))
                }
                sections.forEach { (title, names) ->
                    item {
                        Text("$title (${names.size})", Modifier.padding(top = 8.dp), fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.primary)
                    }
                    items(names.sortedBy { it.lowercase() }) { entry ->
                        Text(entry.ifBlank { untitled }, Modifier.padding(start = 12.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                item {
                    Text(T("Van een gewijzigd item blijft de oudere versie in de geschiedenis. Het andere bestand verandert niet.",
                        "The older version of a changed item stays in its history. The other file does not change."),
                        Modifier.padding(top = 8.dp), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        },
        confirmButton = { Button(onClick = vm::confirmMerge) { Text(T("Samenvoegen", "Merge")) } },
        dismissButton = { TextButton(onClick = vm::cancelMerge) { Text(T("Annuleren", "Cancel")) } },
    )
}

@Composable
private fun KeyDialog(vm: MainViewModel, merge: MergeState) {
    // Gewoon remember (niet in de opgeslagen schermstatus) en na elke poging gewist
    var password by remember { mutableStateOf("") }
    val keyfileLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { picked ->
        picked?.let(vm::mergeKeyfileChosen)
    }
    fun submit() {
        vm.mergeWithPassword(password)
        password = ""
    }
    AlertDialog(
        onDismissRequest = vm::cancelMerge,
        title = { Text(T("Samenvoegen", "Merge")) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(T("${merge.name} heeft een ander hoofdwachtwoord of sleutelbestand dan deze database. Vul de gegevens van dat bestand in.",
                    "${merge.name} has a different master password or key file than this database. Enter the details of that file."))
                PasswordField(password, { password = it }, T("Hoofdwachtwoord", "Master password"), onDone = ::submit)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.Key, null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.width(8.dp))
                    Text(merge.keyfileName.ifEmpty { T("Geen sleutelbestand", "No key file") }, Modifier.weight(1f),
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                    if (merge.keyfile != null) {
                        IconButton(onClick = { vm.mergeKeyfileChosen(null) }) { Icon(Icons.Default.Close, T("Geen sleutelbestand", "No key file")) }
                    }
                    TextButton(onClick = { keyfileLauncher.launch(arrayOf("*/*")) }) { Text(T("Kiezen", "Choose")) }
                }
                if (merge.error.isNotEmpty()) Text(merge.error, color = MaterialTheme.colorScheme.error)
            }
        },
        confirmButton = { Button(onClick = ::submit) { Text(T("Verder", "Continue")) } },
        dismissButton = { TextButton(onClick = vm::cancelMerge) { Text(T("Annuleren", "Cancel")) } },
    )
}
