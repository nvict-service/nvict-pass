package nl.nvict.pass.ui

import android.app.Activity
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Autorenew
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import nl.nvict.pass.R
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Generator
import nl.nvict.pass.data.Keyfile
import nl.nvict.pass.data.Strength
import nl.nvict.pass.data.T
import nl.nvict.pass.data.Vault
import nl.nvict.pass.security.BiometricVault
import java.util.UUID

private const val KDBX_MIME = "application/octet-stream"

@Composable
fun App(vm: MainViewModel, onCopy: (String, String) -> Int) {
    val state by vm.state.collectAsState()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(state.message) {
        if (state.message.isNotEmpty()) {
            snackbar.showSnackbar(state.message)
            vm.clearMessage()
        }
    }
    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { padding ->
        Box(Modifier.padding(padding).fillMaxSize().imePadding()) {
            when (val screen = state.screen) {
                Screen.Start -> StartScreen(vm, state)
                is Screen.Unlock -> UnlockScreen(vm, state, screen.uri)
                Screen.Create -> CreateScreen(vm, state)
                Screen.Entries -> EntriesScreen(vm, state, onCopy)
                is Screen.Edit -> EditScreen(vm, state, screen.uuid)
                Screen.Settings -> SettingsScreen(vm)
            }
            if (state.busy) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
                        Row(Modifier.padding(20.dp), verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(Modifier.size(28.dp))
                            Spacer(Modifier.width(16.dp))
                            Text(state.busyText)
                        }
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ onderdelen

@Composable
private fun Logo(size: Int) {
    Image(painterResource(R.drawable.app_logo), contentDescription = null, modifier = Modifier.size(size.dp))
}

@Composable
private fun PasswordField(
    value: String,
    onChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    onDone: (() -> Unit)? = null,
    trailingExtra: (@Composable () -> Unit)? = null,
) {
    var visible by remember { mutableStateOf(false) }
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        singleLine = true,
        modifier = modifier.fillMaxWidth(),
        textStyle = MaterialTheme.typography.bodyLarge.copy(fontFamily = FontFamily.Monospace),
        visualTransformation = if (visible) VisualTransformation.None else PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(
            keyboardType = KeyboardType.Password, autoCorrectEnabled = false,
            imeAction = if (onDone != null) ImeAction.Done else ImeAction.Next,
        ),
        keyboardActions = KeyboardActions(onDone = { onDone?.invoke() }),
        trailingIcon = {
            Row {
                trailingExtra?.invoke()
                IconButton(onClick = { visible = !visible }) {
                    Icon(if (visible) Icons.Default.VisibilityOff else Icons.Default.Visibility,
                        contentDescription = T("Tonen of verbergen", "Show or hide"))
                }
            }
        },
    )
}

@Composable
private fun StrengthMeter(password: String) {
    if (password.isEmpty()) return
    val score = Strength.score(password)
    val color = when (score) {
        0, 1 -> NVictColors.Error
        2 -> NVictColors.Warning
        else -> NVictColors.Success
    }
    Column(Modifier.fillMaxWidth().padding(top = 4.dp)) {
        LinearProgressIndicator(
            progress = { (score + 1) / 5f },
            color = color,
            trackColor = MaterialTheme.colorScheme.outlineVariant,
            modifier = Modifier.fillMaxWidth(),
        )
        Text(T("Sterkte: ", "Strength: ") + Strength.label(score), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun ErrorText(text: String) {
    if (text.isNotEmpty()) {
        Text(text, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(vertical = 6.dp))
    }
}

@Composable
private fun Notice(text: String, color: Color = MaterialTheme.colorScheme.primary) {
    Card(
        colors = CardDefaults.cardColors(containerColor = color.copy(alpha = 0.10f)),
        modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
    ) {
        Text(text, modifier = Modifier.padding(12.dp), style = MaterialTheme.typography.bodyMedium)
    }
}

// ------------------------------------------------------------------ start

@Composable
private fun StartScreen(vm: MainViewModel, state: UiState) {
    val openLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri?.let(vm::databaseChosen)
    }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Spacer(Modifier.height(24.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Logo(56)
            Spacer(Modifier.width(14.dp))
            Column {
                Text("NVict Pass", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold)
                Text(T("Al je wachtwoorden veilig op één plek", "All your passwords safe in one place"),
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Spacer(Modifier.height(12.dp))
        Button(onClick = { openLauncher.launch(arrayOf("*/*")) }, modifier = Modifier.fillMaxWidth().height(52.dp)) {
            Icon(Icons.Default.FolderOpen, null)
            Spacer(Modifier.width(8.dp))
            Text(T("Database openen", "Open database"))
        }
        OutlinedButton(onClick = vm::showCreate, modifier = Modifier.fillMaxWidth().height(52.dp)) {
            Icon(Icons.Default.Add, null)
            Spacer(Modifier.width(8.dp))
            Text(T("Nieuwe database maken", "Create a new database"))
        }
        Notice(T(
            "Gebruik je NVict Pass al op je pc? Kies dan Database openen en selecteer het bestand via de app van je cloud " +
                "(OneDrive, Google Drive, Dropbox, Synology Drive, Nextcloud). Wijzigingen op beide apparaten worden samengevoegd.",
            "Already using NVict Pass on your PC? Choose Open database and select the file through your cloud app " +
                "(OneDrive, Google Drive, Dropbox, Synology Drive, Nextcloud). Changes on both devices are merged."))
        if (state.recent.isNotEmpty()) {
            Text(T("Recent geopend", "Recently opened"), style = MaterialTheme.typography.titleMedium)
            state.recent.forEach { item ->
                var menu by remember { mutableStateOf(false) }
                Card(
                    Modifier.fillMaxWidth().clickable { vm.showUnlock(item.uri) },
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                ) {
                    ListItem(
                        headlineContent = { Text(item.name.ifBlank { T("Database", "Database") }) },
                        supportingContent = { Text(Uri.parse(item.uri).authority ?: "", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                        trailingContent = {
                            Box {
                                IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, null) }
                                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                                    DropdownMenuItem(
                                        text = { Text(T("Uit deze lijst verwijderen", "Remove from this list")) },
                                        onClick = { menu = false; vm.forgetRecent(item.uri) },
                                    )
                                }
                            }
                        },
                    )
                }
            }
        }
    }
}

// ------------------------------------------------------------------ ontgrendelen

@Composable
private fun UnlockScreen(vm: MainViewModel, state: UiState, uri: String) {
    val context = LocalContext.current
    var password by rememberSaveable(uri) { mutableStateOf("") }
    var restoring by remember { mutableStateOf(false) }
    val keyfileLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { picked ->
        picked?.let(vm::keyfileChosen)
    }
    val name = remember(uri) { Vault.displayName(context, Uri.parse(uri)).removeSuffix(".kdbx") }
    BackHandler { vm.showStart() }
    LaunchedEffect(uri, state.biometricStatus) {
        if (state.biometricStatus == BiometricVault.Status.VALID) vm.unlockWithBiometric()
    }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Spacer(Modifier.height(16.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Logo(44)
            Spacer(Modifier.width(12.dp))
            Column {
                Text(name, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                Text(Uri.parse(uri).authority ?: "", style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        if (state.biometricStatus == BiometricVault.Status.VALID) {
            Button(onClick = vm::unlockWithBiometric, modifier = Modifier.fillMaxWidth().height(52.dp)) {
                Icon(Icons.Default.Fingerprint, null)
                Spacer(Modifier.width(8.dp))
                Text(T("Ontgrendel met vingerafdruk", "Unlock with fingerprint"))
            }
            Text(T("of met je hoofdwachtwoord:", "or with your master password:"), color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        PasswordField(password, { password = it }, T("Hoofdwachtwoord", "Master password"),
            onDone = { vm.unlockWithPassword(password) })
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.Key, null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.width(8.dp))
            Text(
                state.unlockKeyfileName.ifEmpty { T("Geen sleutelbestand", "No key file") },
                modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis,
            )
            if (state.unlockKeyfile.isNotEmpty()) {
                IconButton(onClick = vm::clearKeyfile) { Icon(Icons.Default.Close, T("Geen sleutelbestand", "No key file")) }
            }
            TextButton(onClick = { keyfileLauncher.launch(arrayOf("*/*")) }) { Text(T("Kiezen", "Choose")) }
        }
        TextButton(onClick = { restoring = true }) {
            Text(T("Sleutelbestand kwijt? Herstel met de code van je noodblad", "Lost the key file? Restore with your emergency sheet code"))
        }
        if (state.biometricAvailable && state.biometricStatus != BiometricVault.Status.VALID) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.clickable { vm.setUseBiometric(!state.useBiometric) }) {
                Checkbox(checked = state.useBiometric, onCheckedChange = vm::setUseBiometric)
                Text(T("Voortaan ontgrendelen met vingerafdruk", "Unlock with fingerprint from now on"))
            }
        }
        if (state.biometricStatus == BiometricVault.Status.NONE && BiometricVault.available(context) && state.useBiometric) {
            Text(T("Om de ${vm.prefs.biometricDays} dagen vraagt NVict Pass toch je hoofdwachtwoord, zodat je het niet vergeet.",
                "Every ${vm.prefs.biometricDays} days NVict Pass still asks for your master password, so you do not forget it."),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        ErrorText(state.error)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            OutlinedButton(onClick = vm::showStart) { Text(T("Terug", "Back")) }
            Button(onClick = { vm.unlockWithPassword(password) }, enabled = !state.busy) { Text(T("Ontgrendelen", "Unlock")) }
        }
    }
    if (restoring) RestoreKeyDialog(vm, name) { restoring = false }
}

@Composable
private fun RestoreKeyDialog(vm: MainViewModel, dbName: String, onClose: () -> Unit) {
    var code by remember { mutableStateOf("") }
    var check by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    val saveLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(KDBX_MIME)) { target ->
        if (target != null) {
            if (vm.restoreKeyfile(code, check, target)) onClose() else error = T("De code klopt niet.", "The code is not correct.")
        }
    }
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(T("Sleutelbestand herstellen", "Restore key file")) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(T("Typ de herstelcode (16 blokken van 4 tekens) en het controlegetal van je noodblad over.",
                    "Type the recovery code (16 blocks of 4 characters) and the checksum from your emergency sheet."))
                OutlinedTextField(code, { code = it; error = "" }, label = { Text(T("Herstelcode", "Recovery code")) },
                    textStyle = MaterialTheme.typography.bodyLarge.copy(fontFamily = FontFamily.Monospace),
                    keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Ascii))
                OutlinedTextField(check, { check = it; error = "" }, label = { Text(T("Controlegetal", "Checksum")) },
                    singleLine = true, textStyle = MaterialTheme.typography.bodyLarge.copy(fontFamily = FontFamily.Monospace),
                    keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Ascii))
                ErrorText(error)
            }
        },
        confirmButton = {
            TextButton(onClick = {
                if (Keyfile.keyFromRecoveryCode(code, check) == null) {
                    error = T("De code klopt niet met het controlegetal. Controleer op typfouten.",
                        "The code does not match the checksum. Check for typing errors.")
                } else {
                    saveLauncher.launch("$dbName.keyx")
                }
            }) { Text(T("Herstellen en opslaan", "Restore and save")) }
        },
        dismissButton = { TextButton(onClick = onClose) { Text(T("Annuleren", "Cancel")) } },
    )
}

// ------------------------------------------------------------------ nieuwe database

@Composable
private fun CreateScreen(vm: MainViewModel, state: UiState) {
    val context = LocalContext.current
    var step by rememberSaveable { mutableIntStateOf(0) }
    var name by rememberSaveable { mutableStateOf(T("Mijn wachtwoorden", "My passwords")) }
    var target by remember { mutableStateOf<Uri?>(null) }
    var password by remember { mutableStateOf("") }
    var repeat by remember { mutableStateOf("") }
    var useKeyfile by remember { mutableStateOf(false) }
    var keyfileTarget by remember { mutableStateOf<Uri?>(null) }
    var key by remember { mutableStateOf<ByteArray?>(null) }
    var useBiometric by remember { mutableStateOf(BiometricVault.available(context)) }
    var confirmed by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }

    val dbLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(KDBX_MIME)) { uri ->
        if (uri != null) { target = uri; error = ""; step = 1 }
    }
    val keyLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(KDBX_MIME)) { uri ->
        if (uri != null) { keyfileTarget = uri; key = Keyfile.generateKey(); error = ""; step = 3 }
    }
    BackHandler { if (step > 0) step-- else vm.showStart() }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text(T("Nieuwe database", "New database") + "  ·  " + T("stap", "step") + " ${step + 1}/4",
            style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
        when (step) {
            0 -> {
                Text(T("Naam en plek", "Name and location"), style = MaterialTheme.typography.headlineSmall)
                OutlinedTextField(name, { name = it }, label = { Text(T("Naam van de database", "Database name")) },
                    singleLine = true, modifier = Modifier.fillMaxWidth())
                Notice(T(
                    "Bewaar de database in een cloudmap (OneDrive, Google Drive, Dropbox, ...) als je hem ook op je pc of " +
                        "een ander apparaat wilt gebruiken. De database is versleuteld: de cloud kan je wachtwoorden niet lezen.",
                    "Save the database in a cloud folder (OneDrive, Google Drive, Dropbox, ...) if you also want to use it on " +
                        "your PC or another device. The database is encrypted: the cloud cannot read your passwords."))
                Button(onClick = { dbLauncher.launch("${name.trim().ifEmpty { "NVict Pass" }}.kdbx") },
                    enabled = name.isNotBlank(), modifier = Modifier.fillMaxWidth()) {
                    Text(T("Kies waar je de database bewaart", "Choose where to save the database"))
                }
            }
            1 -> {
                Text(T("Hoofdwachtwoord", "Master password"), style = MaterialTheme.typography.headlineSmall)
                Notice(T("Er is geen 'wachtwoord vergeten'. Niemand kan je hoofdwachtwoord terughalen, ook NVict niet. " +
                    "Daarom schrijf je het straks op het noodblad.",
                    "There is no 'forgot password'. Nobody can recover your master password, not even NVict. " +
                        "That is why you will write it on the emergency sheet."), NVictColors.Error)
                PasswordField(password, { password = it; error = "" }, T("Hoofdwachtwoord", "Master password"))
                StrengthMeter(password)
                PasswordField(repeat, { repeat = it; error = "" }, T("Herhaal het hoofdwachtwoord", "Repeat the master password"))
                Text(T("Tip: vier of vijf losse woorden met een cijfer of teken ertussen, bijvoorbeeld Fiets-Tomaat-Wolk-Haven7 (bedenk je eigen!).",
                    "Tip: four or five unrelated words with a digit or symbol in between, for example Bicycle-Tomato-Cloud-Harbour7 (think of your own!)."),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                ErrorText(error)
                Button(onClick = {
                    error = when {
                        password != repeat -> T("De twee wachtwoorden zijn niet gelijk.", "The two passwords do not match.")
                        Strength.score(password) < Strength.MASTER_MIN -> T("Dit wachtwoord is te zwak. Kies een langer wachtwoord (minimaal 'Sterk').",
                            "This password is too weak. Choose a longer password (at least 'Strong').")
                        else -> ""
                    }
                    if (error.isEmpty()) step = 2
                }, modifier = Modifier.fillMaxWidth()) { Text(T("Volgende", "Next")) }
            }
            2 -> {
                Text(T("Extra beveiliging", "Extra security"), style = MaterialTheme.typography.headlineSmall)
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.clickable { useKeyfile = !useKeyfile }) {
                    Checkbox(useKeyfile, { useKeyfile = it })
                    Text(T("Sleutelbestand gebruiken", "Use a key file"))
                }
                Text(T("Naast het wachtwoord is dan ook een bestand nodig. Bewaar het niet in dezelfde map als de database. " +
                    "Op het noodblad komt een herstelcode voor als je het kwijtraakt.",
                    "Besides the password, a file is then needed. Do not keep it in the same folder as the database. " +
                        "The emergency sheet gets a recovery code in case you lose it."),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (BiometricVault.available(context)) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.clickable { useBiometric = !useBiometric }) {
                        Checkbox(useBiometric, { useBiometric = it })
                        Text(T("Ontgrendelen met vingerafdruk of gezicht", "Unlock with fingerprint or face"))
                    }
                }
                Button(onClick = {
                    if (useKeyfile) keyLauncher.launch("${name.trim()}.keyx") else { keyfileTarget = null; key = null; step = 3 }
                }, modifier = Modifier.fillMaxWidth()) {
                    Text(if (useKeyfile) T("Kies waar je het sleutelbestand bewaart", "Choose where to save the key file") else T("Volgende", "Next"))
                }
            }
            else -> {
                Text(T("Noodblad", "Emergency sheet"), style = MaterialTheme.typography.headlineSmall)
                Text(T("Print het noodblad, schrijf er met de hand je hoofdwachtwoord op en berg het veilig op. " +
                    "Ben je je wachtwoord ooit kwijt, dan is dit blad de enige manier om weer bij je gegevens te komen.",
                    "Print the emergency sheet, write your master password on it by hand and keep it safe. " +
                        "If you ever forget your password, this sheet is the only way to get back to your data."))
                Button(onClick = {
                    val activity = context as? Activity ?: return@Button
                    val location = target?.let { Vault.displayName(context, it) + " (" + (it.authority ?: "") + ")" } ?: ""
                    val keyName = keyfileTarget?.let { Vault.displayName(context, it) }
                    EmergencySheet.print(activity, EmergencySheet.html(name.trim(), location, keyName, key))
                }, modifier = Modifier.fillMaxWidth()) { Text(T("Noodblad afdrukken", "Print emergency sheet")) }
                Text(T("Kies een echte printer. 'Opslaan als PDF' maakt een bestand dat gekopieerd of gestolen kan worden.",
                    "Choose a real printer. 'Save as PDF' creates a file that can be copied or stolen."),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.clickable { confirmed = !confirmed }) {
                    Checkbox(confirmed, { confirmed = it })
                    Text(T("Ik heb het noodblad afgedrukt, mijn hoofdwachtwoord erop geschreven en het veilig opgeborgen.",
                        "I have printed the emergency sheet, written my master password on it and stored it safely."))
                }
                ErrorText(state.error)
                Button(onClick = {
                    target?.let { vm.createDatabase(it, name.trim(), password, keyfileTarget, key, useBiometric) }
                }, enabled = confirmed && target != null && !state.busy, modifier = Modifier.fillMaxWidth()) {
                    Text(T("Database maken", "Create database"))
                }
            }
        }
        if (step > 0) TextButton(onClick = { step-- }) { Text(T("Vorige", "Back")) }
        else TextButton(onClick = vm::showStart) { Text(T("Annuleren", "Cancel")) }
    }
}

// ------------------------------------------------------------------ kluis

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun EntriesScreen(vm: MainViewModel, state: UiState, onCopy: (String, String) -> Int) {
    val context = LocalContext.current
    var query by rememberSaveable { mutableStateOf("") }
    var menu by remember { mutableStateOf(false) }
    var selected by remember { mutableStateOf<EntryItem?>(null) }
    var generator by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf<EntryItem?>(null) }
    val filtered = remember(state.entries, query) {
        val q = query.trim().lowercase()
        if (q.isEmpty()) state.entries
        else state.entries.filter { it.title.lowercase().contains(q) || it.username.lowercase().contains(q) || it.url.lowercase().contains(q) }
    }
    BackHandler { vm.lockVault() }

    fun copy(value: String, what: String) {
        if (value.isEmpty()) return
        val seconds = onCopy(value, what)
        val text = if (seconds > 0) T("$what gekopieerd, wordt over $seconds s gewist.", "$what copied, cleared in $seconds s.")
        else T("$what gekopieerd.", "$what copied.")
        android.widget.Toast.makeText(context, text, android.widget.Toast.LENGTH_SHORT).show()
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(state.vaultName, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                actions = {
                    IconButton(onClick = vm::lockVault) { Icon(Icons.Default.Lock, T("Vergrendelen", "Lock")) }
                    Box {
                        IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, T("Menu", "Menu")) }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                            DropdownMenuItem(text = { Text(T("Wachtwoordgenerator", "Password generator")) },
                                onClick = { menu = false; generator = true })
                            DropdownMenuItem(text = { Text(T("Nu synchroniseren", "Sync now")) },
                                onClick = { menu = false; vm.refresh(showResult = true) })
                            DropdownMenuItem(text = { Text(T("Instellingen", "Settings")) },
                                onClick = { menu = false; vm.showSettings() })
                        }
                    }
                },
            )
        },
        floatingActionButton = {
            FloatingActionButton(onClick = { vm.showEdit(null) }) { Icon(Icons.Default.Add, T("Nieuw item", "New item")) }
        },
    ) { padding ->
        Column(Modifier.padding(padding).fillMaxSize()) {
            OutlinedTextField(
                value = query, onValueChange = { query = it },
                placeholder = { Text(T("Zoeken…", "Search…")) },
                leadingIcon = { Icon(Icons.Default.Search, null) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
            )
            if (state.entries.isEmpty()) {
                Text(T("Nog geen items. Tik op + om je eerste wachtwoord toe te voegen.", "No items yet. Tap + to add your first password."),
                    modifier = Modifier.padding(24.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            LazyColumn(Modifier.fillMaxSize()) {
                items(filtered, key = { it.uuid }) { item ->
                    ListItem(
                        headlineContent = { Text(item.title, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                        supportingContent = { Text(item.username, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                        trailingContent = {
                            IconButton(onClick = { copy(item.password, T("Wachtwoord", "Password")) }) {
                                Icon(Icons.Default.ContentCopy, T("Kopieer wachtwoord", "Copy password"))
                            }
                        },
                        modifier = Modifier.clickable { selected = item },
                    )
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                }
            }
        }
    }

    selected?.let { item ->
        AlertDialog(
            onDismissRequest = { selected = null },
            title = { Text(item.title) },
            text = {
                Column {
                    if (item.username.isNotEmpty()) Text(item.username, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (item.url.isNotEmpty()) Text(item.url, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2)
                    Spacer(Modifier.height(8.dp))
                    ActionRow(Icons.Default.Person, T("Kopieer gebruikersnaam", "Copy username")) {
                        copy(item.username, T("Gebruikersnaam", "Username")); selected = null
                    }
                    ActionRow(Icons.Default.ContentCopy, T("Kopieer wachtwoord", "Copy password")) {
                        copy(item.password, T("Wachtwoord", "Password")); selected = null
                    }
                    if (item.url.isNotEmpty()) {
                        ActionRow(Icons.AutoMirrored.Filled.OpenInNew, T("Open website", "Open website")) {
                            openUrl(context, item.url); selected = null
                        }
                    }
                    ActionRow(Icons.Default.Edit, T("Bewerken", "Edit")) { selected = null; vm.showEdit(item.uuid) }
                    ActionRow(Icons.Default.Delete, T("Verwijderen", "Delete")) { selected = null; confirmDelete = item }
                }
            },
            confirmButton = { TextButton(onClick = { selected = null }) { Text(T("Sluiten", "Close")) } },
        )
    }
    confirmDelete?.let { item ->
        AlertDialog(
            onDismissRequest = { confirmDelete = null },
            title = { Text(T("Verwijderen?", "Delete?")) },
            text = { Text(T("'${item.title}' verwijderen? Dit geldt ook op je andere apparaten.",
                "Delete '${item.title}'? This also applies to your other devices.")) },
            confirmButton = { TextButton(onClick = { confirmDelete = null; vm.delete(item.uuid) }) { Text(T("Verwijderen", "Delete")) } },
            dismissButton = { TextButton(onClick = { confirmDelete = null }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
    if (generator) GeneratorDialog(onClose = { generator = false }, onUse = null, onCopy = { copy(it, T("Wachtwoord", "Password")) })
}

@Composable
private fun ActionRow(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.width(16.dp))
        Text(text)
    }
}

private fun openUrl(context: android.content.Context, url: String) {
    val full = if (url.contains("://")) url else "https://$url"
    val uri = Uri.parse(full)
    if (uri.scheme !in setOf("http", "https")) return
    try {
        context.startActivity(Intent(Intent.ACTION_VIEW, uri))
    } catch (_: Exception) {
    }
}

// ------------------------------------------------------------------ bewerken

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun EditScreen(vm: MainViewModel, state: UiState, uuid: UUID?) {
    val existing = remember(uuid) { uuid?.let(vm::entry) }
    var title by rememberSaveable { mutableStateOf(existing?.title ?: "") }
    var username by rememberSaveable { mutableStateOf(existing?.username ?: "") }
    var password by remember { mutableStateOf(existing?.password ?: Generator.generate()) }
    var url by rememberSaveable { mutableStateOf(existing?.url ?: "") }
    var error by remember { mutableStateOf("") }
    var generator by remember { mutableStateOf(false) }
    BackHandler { vm.showEntries() }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(if (uuid == null) T("Nieuw item", "New item") else T("Item bewerken", "Edit item")) },
                navigationIcon = { IconButton(onClick = vm::showEntries) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
            )
        },
    ) { padding ->
        Column(
            Modifier.padding(padding).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            OutlinedTextField(title, { title = it; error = "" }, label = { Text(T("Titel", "Title")) },
                placeholder = { Text(T("Bijvoorbeeld: Bank, Gmail, Netflix", "For example: Bank, Gmail, Netflix")) },
                singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(username, { username = it }, label = { Text(T("Gebruikersnaam", "Username")) },
                singleLine = true, modifier = Modifier.fillMaxWidth(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, autoCorrectEnabled = false))
            PasswordField(password, { password = it }, T("Wachtwoord", "Password"), trailingExtra = {
                IconButton(onClick = { generator = true }) { Icon(Icons.Default.Autorenew, T("Genereer", "Generate")) }
            })
            StrengthMeter(password)
            OutlinedTextField(url, { url = it }, label = { Text(T("Website", "Website")) }, singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, autoCorrectEnabled = false))
            ErrorText(error.ifEmpty { state.error })
            Button(onClick = {
                if (title.isBlank()) {
                    error = T("Geef het item een titel.", "Give the item a title.")
                } else {
                    val fixedUrl = url.trim().let { if (it.isNotEmpty() && !it.contains("://")) "https://$it" else it }
                    vm.save(uuid, title.trim(), username.trim(), password, fixedUrl)
                }
            }, enabled = !state.busy, modifier = Modifier.fillMaxWidth()) { Text(T("Opslaan", "Save")) }
        }
    }
    if (generator) GeneratorDialog(onClose = { generator = false }, onUse = { password = it; generator = false }, onCopy = null)
}

// ------------------------------------------------------------------ generator

@Composable
private fun GeneratorDialog(onClose: () -> Unit, onUse: ((String) -> Unit)?, onCopy: ((String) -> Unit)?) {
    var length by remember { mutableIntStateOf(20) }
    var symbols by remember { mutableStateOf(true) }
    var digits by remember { mutableStateOf(true) }
    var upper by remember { mutableStateOf(true) }
    var counter by remember { mutableIntStateOf(0) }
    val value = remember(length, symbols, digits, upper, counter) {
        Generator.generate(Generator.Options(length = length, upper = upper, digits = digits, symbols = symbols))
    }
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(T("Wachtwoordgenerator", "Password generator")) },
        text = {
            Column {
                Text(value, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.titleMedium)
                StrengthMeter(value)
                Spacer(Modifier.height(8.dp))
                Text(T("Lengte: ", "Length: ") + length)
                Slider(value = length.toFloat(), onValueChange = { length = it.toInt() }, valueRange = 8f..64f)
                Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(upper, { upper = it }); Text(T("Hoofdletters", "Upper case")) }
                Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(digits, { digits = it }); Text(T("Cijfers", "Digits")) }
                Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(symbols, { symbols = it }); Text(T("Tekens", "Symbols")) }
                TextButton(onClick = { counter++ }) {
                    Icon(Icons.Default.Autorenew, null)
                    Spacer(Modifier.width(6.dp))
                    Text(T("Nieuw wachtwoord", "New password"))
                }
            }
        },
        confirmButton = {
            if (onUse != null) TextButton(onClick = { onUse(value) }) { Text(T("Gebruiken", "Use")) }
            else TextButton(onClick = { onCopy?.invoke(value); onClose() }) { Text(T("Kopiëren", "Copy")) }
        },
        dismissButton = { TextButton(onClick = onClose) { Text(T("Sluiten", "Close")) } },
    )
}

// ------------------------------------------------------------------ instellingen

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SettingsScreen(vm: MainViewModel) {
    var autolock by remember { mutableIntStateOf(vm.prefs.autolockMinutes) }
    var clipboard by remember { mutableIntStateOf(vm.prefs.clipboardSeconds) }
    var days by remember { mutableIntStateOf(vm.prefs.biometricDays) }
    BackHandler { vm.showEntries() }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(T("Instellingen", "Settings")) },
                navigationIcon = { IconButton(onClick = vm::showEntries) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
            )
        },
    ) { padding ->
        Column(Modifier.padding(padding).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(T("Vergrendelen na ", "Lock after ") +
                (if (autolock == 0) T("direct", "immediately") else "$autolock min") +
                T(" in de achtergrond", " in the background"))
            Slider(autolock.toFloat(), { autolock = it.toInt(); vm.prefs.autolockMinutes = autolock }, valueRange = 0f..30f, steps = 29)
            Text(T("Klembord wissen na ", "Clear clipboard after ") + "$clipboard s")
            Slider(clipboard.toFloat(), { clipboard = it.toInt(); vm.prefs.clipboardSeconds = clipboard }, valueRange = 10f..120f)
            Text(T("Hoofdwachtwoord vragen na ", "Ask master password after ") + days + T(" dagen", " days"))
            Slider(days.toFloat(), { days = it.toInt(); vm.prefs.biometricDays = days }, valueRange = 1f..30f, steps = 28)
            HorizontalDivider()
            Text("NVict Pass ${nl.nvict.pass.BuildConfig.VERSION_NAME}", fontWeight = FontWeight.SemiBold)
            Text(T("Open source (GPL-3.0). KeePass-formaat (KDBX 4). www.nvict.nl",
                "Open source (GPL-3.0). KeePass format (KDBX 4). www.nvict.nl"),
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            val context = LocalContext.current
            Row {
                TextButton(onClick = { openUrl(context, LEGAL_URL + "privacy.html") }) {
                    Text(T("Privacyverklaring", "Privacy statement"))
                }
                TextButton(onClick = { openUrl(context, LEGAL_URL + "disclaimer.html") }) { Text("Disclaimer") }
            }
        }
    }
}

private const val LEGAL_URL = "https://www.nvict.nl/software/NVict_Pass/"
