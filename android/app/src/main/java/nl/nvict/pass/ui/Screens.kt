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
import androidx.compose.material.icons.outlined.Info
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
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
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
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.material.icons.filled.Print
import androidx.compose.material3.Tab
import androidx.compose.material3.ScrollableTabRow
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
import androidx.lifecycle.compose.LifecycleResumeEffect
import nl.nvict.pass.R
import nl.nvict.pass.autofill.AutofillSetup
import nl.nvict.pass.passkey.PasskeySetup
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Generator
import nl.nvict.pass.data.Keyfile
import nl.nvict.pass.data.RecentDatabase
import nl.nvict.pass.data.Strength
import nl.nvict.pass.data.T
import nl.nvict.pass.data.Vault
import nl.nvict.pass.security.BiometricVault
import java.util.UUID
import nl.nvict.pass.data.Passphrase
import nl.nvict.pass.data.Prefs
import androidx.compose.material3.FilterChip
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.material.icons.filled.FileDownload
import androidx.compose.material.icons.filled.FileUpload
import nl.nvict.pass.data.Look

internal const val KDBX_MIME = "application/octet-stream"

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
                Screen.Start -> Column(Modifier.fillMaxSize()) {
                    DatabaseTabs(vm, state)
                    Box(Modifier.weight(1f)) { StartScreen(vm, state) }
                }
                is Screen.Unlock -> Column(Modifier.fillMaxSize()) {
                    DatabaseTabs(vm, state)
                    Box(Modifier.weight(1f)) { UnlockScreen(vm, state, screen.uri) }
                }
                Screen.Create -> CreateScreen(vm, state)
                Screen.Entries -> {
                    EntriesScreen(vm, state, onCopy)
                    AutofillOffer(vm.prefs)
                }
                is Screen.Detail -> DetailScreen(vm, state, screen.uuid, onCopy)
                is Screen.Edit -> EditScreen(vm, state, screen.uuid)
                Screen.Settings -> SettingsScreen(vm, state)
                Screen.ChangePassword -> ChangePasswordScreen(vm, state)
                Screen.Trash -> TrashScreen(vm, state)
                Screen.Health -> HealthScreen(vm, state)
                is Screen.History -> HistoryScreen(vm, state, screen.uuid)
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
internal fun Logo(size: Int) {
    Image(painterResource(R.drawable.app_logo), contentDescription = null, modifier = Modifier.size(size.dp))
}

@Composable
internal fun PasswordField(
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
internal fun StrengthMeter(password: String) {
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
internal fun ErrorText(text: String) {
    if (text.isNotEmpty()) {
        Text(text, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(vertical = 6.dp))
    }
}

@Composable
internal fun Notice(text: String, color: Color = MaterialTheme.colorScheme.primary) {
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
    // Via + geopend terwijl er al tabbladen zijn: terug = naar het tabblad vooraan
    if (state.vaultUri.isNotEmpty() && state.tabs.any { it.uri == state.vaultUri }) BackHandler { vm.selectTab(state.vaultUri) }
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
        val favorites = state.recent.filter { it.favorite }
        val others = state.recent.filter { !it.favorite }
        if (favorites.isNotEmpty()) {
            Text(T("Favorieten", "Favourites"), style = MaterialTheme.typography.titleMedium)
            favorites.forEach { DatabaseCard(vm, it) }
        }
        if (others.isNotEmpty()) {
            Text(T("Recent geopend", "Recently opened"), style = MaterialTheme.typography.titleMedium)
            others.forEach { DatabaseCard(vm, it) }
        }
    }
}

/** Een database in de lijst op het beginscherm: tikken = openen, ster = favoriet. */
@Composable
private fun DatabaseCard(vm: MainViewModel, item: RecentDatabase) {
    var menu by remember { mutableStateOf(false) }
    Card(
        Modifier.fillMaxWidth().clickable { vm.switchTo(item.uri) },
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
    ) {
        ListItem(
            colors = ListItemDefaults.colors(containerColor = Color.Transparent),
            leadingContent = { Logo(36) },
            headlineContent = { Text(item.name.ifBlank { T("Database", "Database") }, fontWeight = FontWeight.SemiBold) },
            supportingContent = { Text(Uri.parse(item.uri).authority ?: "", maxLines = 1, overflow = TextOverflow.Ellipsis) },
            trailingContent = {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = { vm.setFavorite(item.uri, !item.favorite) }) {
                        Icon(
                            if (item.favorite) Icons.Default.Star else Icons.Default.StarBorder,
                            if (item.favorite) T("Geen favoriet meer", "Remove from favourites") else T("Favoriet maken", "Make favourite"),
                            tint = if (item.favorite) NVictColors.Warning else MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    Box {
                        IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, null) }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                            DropdownMenuItem(
                                text = { Text(T("Uit deze lijst verwijderen", "Remove from this list")) },
                                leadingIcon = { Icon(Icons.Default.Close, null) },
                                onClick = { menu = false; vm.forgetRecent(item.uri) },
                            )
                        }
                    }
                }
            },
        )
    }
}

// ------------------------------------------------------------------ ontgrendelen

@Composable
private fun UnlockScreen(vm: MainViewModel, state: UiState, uri: String) {
    val context = LocalContext.current
    // Gewoon remember (niet in de opgeslagen schermstatus) en na elke poging gewist
    var password by remember(uri) { mutableStateOf("") }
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
            onDone = { vm.unlockWithPassword(password); password = "" })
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
        if (state.biometricStatus == BiometricVault.Status.NONE && BiometricVault.available(context) && state.useBiometric && vm.prefs.biometricDays > 0) {
            Text(T("Om de ${vm.prefs.biometricDays} dagen vraagt NVict Pass toch je hoofdwachtwoord, zodat je het niet vergeet.",
                "Every ${vm.prefs.biometricDays} days NVict Pass still asks for your master password, so you do not forget it."),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        ErrorText(state.error)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            OutlinedButton(onClick = vm::showStart) { Text(T("Terug", "Back")) }
            Button(onClick = { vm.unlockWithPassword(password); password = "" }, enabled = !state.busy) { Text(T("Ontgrendelen", "Unlock")) }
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

// ------------------------------------------------------------------ generator

@Composable
internal fun GeneratorDialog(onClose: () -> Unit, onUse: ((String) -> Unit)?, onCopy: ((String) -> Unit)?) {
    val context = LocalContext.current
    val prefs = remember { Prefs(context) }
    var phrase by rememberSaveable { mutableStateOf(false) }
    var length by remember { mutableIntStateOf(20) }
    var symbols by remember { mutableStateOf(true) }
    var digits by remember { mutableStateOf(true) }
    var upper by remember { mutableStateOf(true) }
    var words by remember { mutableIntStateOf(prefs.passphraseWords) }
    var separator by remember { mutableStateOf("-") }
    var capitalize by remember { mutableStateOf(true) }
    var number by remember { mutableStateOf(true) }
    var counter by remember { mutableIntStateOf(0) }
    val value = remember(phrase, length, symbols, digits, upper, words, separator, capitalize, number, counter) {
        if (phrase) Passphrase.generate(context, Passphrase.Options(words, separator, capitalize, number))
        else Generator.generate(Generator.Options(length = length, upper = upper, digits = digits, symbols = symbols))
    }
    val readable = LocalAppearance.current.readable
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(T("Wachtwoordgenerator", "Password generator")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = !phrase, onClick = { phrase = false }, label = { Text(T("Wachtwoord", "Password")) })
                    FilterChip(selected = phrase, onClick = { phrase = true }, label = { Text(T("Woordenzin", "Passphrase")) })
                }
                Text(if (readable) readablePassword(value) else AnnotatedString(value), fontFamily = FontFamily.Monospace,
                    style = MaterialTheme.typography.titleMedium)
                StrengthMeter(value)
                Spacer(Modifier.height(8.dp))
                if (phrase) {
                    Text(T("Aantal woorden: ", "Number of words: ") + words)
                    Slider(value = words.toFloat(), onValueChange = { words = it.toInt(); prefs.passphraseWords = words },
                        valueRange = Passphrase.MIN_WORDS.toFloat()..Passphrase.MAX_WORDS.toFloat(),
                        steps = Passphrase.MAX_WORDS - Passphrase.MIN_WORDS - 1)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("-" to "-", "." to ".", "_" to "_", " " to T("spatie", "space")).forEach { (sep, label) ->
                            FilterChip(selected = separator == sep, onClick = { separator = sep }, label = { Text(label) })
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(capitalize, { capitalize = it }); Text(T("Hoofdletters", "Capitals")) }
                    Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(number, { number = it }); Text(T("Getal aan het eind", "Number at the end")) }
                } else {
                    Text(T("Lengte: ", "Length: ") + length)
                    Slider(value = length.toFloat(), onValueChange = { length = it.toInt() }, valueRange = 8f..64f)
                    Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(upper, { upper = it }); Text(T("Hoofdletters", "Upper case")) }
                    Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(digits, { digits = it }); Text(T("Cijfers", "Digits")) }
                    Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(symbols, { symbols = it }); Text(T("Tekens", "Symbols")) }
                }
                TextButton(onClick = { counter++ }) {
                    Icon(Icons.Default.Autorenew, null)
                    Spacer(Modifier.width(6.dp))
                    Text(T("Opnieuw", "Again"))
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
private fun SettingsScreen(vm: MainViewModel, state: UiState) {
    val context = LocalContext.current
    var autolock by remember { mutableIntStateOf(vm.prefs.autolockMinutes) }
    var clipboard by remember { mutableIntStateOf(vm.prefs.clipboardSeconds) }
    var days by remember { mutableIntStateOf(vm.prefs.biometricDays) }
    var autofillOn by remember { mutableStateOf(AutofillSetup.isEnabled(context)) }
    val favorite = state.recent.firstOrNull { it.uri == state.vaultUri }?.favorite == true
    var backupFolder by remember { mutableStateOf(vm.prefs.autoBackupFolder) }
    var confirmExport by remember { mutableStateOf(false) }
    val folderLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { picked ->
        if (picked != null) {
            vm.setAutoBackupFolder(picked)
            backupFolder = picked.toString()
        }
    }
    val importLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { picked ->
        if (picked != null) vm.importCsv(picked)
    }
    val exportLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { target ->
        if (target != null) vm.exportCsv(target)
    }
    LifecycleResumeEffect(Unit) {
        autofillOn = AutofillSetup.isEnabled(context)
        onPauseOrDispose { }
    }
    // Tabbladen zoals in IDP lite en NVict Pass voor Windows; elke wijziging geldt meteen
    var tab by rememberSaveable { mutableIntStateOf(0) }
    val tabs = listOf(T("Invullen", "Autofill"), T("Beveiliging", "Security"), T("Uiterlijk", "Appearance"),
        T("Database", "Database"), T("Algemeen", "General"))
    BackHandler { vm.showEntries() }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(T("Instellingen", "Settings")) },
                navigationIcon = { IconButton(onClick = vm::showEntries) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
            )
        },
    ) { padding ->
      Column(Modifier.padding(padding).fillMaxSize()) {
        ScrollableTabRow(selectedTabIndex = tab, edgePadding = 8.dp) {
            tabs.forEachIndexed { index, title ->
                Tab(selected = tab == index, onClick = { tab = index }, text = { Text(title) },
                    selectedContentColor = MaterialTheme.colorScheme.primary,
                    unselectedContentColor = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Column(
            Modifier.fillMaxSize().verticalScroll(remember(tab) { androidx.compose.foundation.ScrollState(0) }).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          when (tab) {
           0 -> {
            SectionTitle(T("Inloggegevens invullen", "Fill in login details"),
                T("NVict Pass vult inlogvelden in apps en browsers in en biedt aan nieuwe inloggegevens op te slaan. " +
                    "Zet daarvoor NVict Pass aan als invuldienst van Android.\n\n" +
                    "In Chrome ook: Chrome › Instellingen › Automatisch invullen-services › Automatisch invullen via een andere service.\n\n" +
                    "Met meer databases open (tabbladen) vult NVict Pass in uit al die databases; nieuwe inloggegevens komen in de database vooraan.",
                    "NVict Pass fills login fields in apps and browsers and offers to save new login details. " +
                        "To do so, turn on NVict Pass as the Android autofill service.\n\n" +
                        "In Chrome also: Chrome › Settings › Autofill services › Autofill using another service.\n\n" +
                        "With several databases open (tabs) NVict Pass fills in from all of them; new login details go to the database in front."))
            if (autofillOn) {
                Text(T("✓ Invuldienst ingeschakeld", "✓ Autofill service enabled"), color = NVictColors.Success, fontWeight = FontWeight.SemiBold)
            } else {
                Button(onClick = { AutofillSetup.request(context) }, modifier = Modifier.fillMaxWidth()) {
                    Text(T("Invuldienst inschakelen", "Turn on autofill service"))
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                if (android.os.Build.VERSION.SDK_INT >= 34) {
                    OutlinedButton(onClick = { PasskeySetup.open(context) }, modifier = Modifier.weight(1f)) {
                        Text(T("NVict Pass kiezen voor passkeys", "Choose NVict Pass for passkeys"))
                    }
                } else {
                    Text(T("Passkeys: vanaf Android 14", "Passkeys: Android 14 and newer"), modifier = Modifier.weight(1f),
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                InfoButton(T("Passkeys", "Passkeys"),
                    T("Met een passkey log je in zonder wachtwoord. NVict Pass bewaart passkeys versleuteld in je kluis, " +
                        "op dezelfde manier als KeePassXC, zodat ze ook op je pc werken.\n\n" +
                        "Zet in het scherm dat opent NVict Pass aan bij 'Wachtwoorden, toegangssleutels en accounts'. " +
                        "Dit kan vanaf Android 14.",
                        "With a passkey you sign in without a password. NVict Pass stores passkeys encrypted in your vault, " +
                            "the same way as KeePassXC, so they also work on your PC.\n\n" +
                            "In the screen that opens, turn on NVict Pass under 'Passwords, passkeys and accounts'. " +
                            "This needs Android 14 or newer."))
            }
           }
           1 -> {
            SectionTitle(T("Beveiliging", "Security"))
            Text(T("Vergrendelen na ", "Lock after ") +
                (if (autolock == 0) T("direct", "immediately") else "$autolock min") +
                T(" in de achtergrond", " in the background"))
            Slider(autolock.toFloat(), { autolock = it.toInt(); vm.prefs.autolockMinutes = autolock }, valueRange = 0f..30f, steps = 29)
            Text(T("Klembord wissen na ", "Clear clipboard after ") + "$clipboard s")
            Slider(clipboard.toFloat(), { clipboard = it.toInt(); vm.prefs.clipboardSeconds = clipboard }, valueRange = 10f..120f)
            SettingSwitch(T("Nooit om het hoofdwachtwoord vragen", "Never ask for the master password"), days == 0,
                T("Je ontgrendelt dan alleen nog met je vingerafdruk. Het noodblad blijft je enige reserve: bewaar het goed.",
                    "You then only unlock with your fingerprint. The emergency sheet remains your only backup: keep it safe.")) { never ->
                if (never) {
                    if (days > 0) vm.prefs.biometricDaysLast = days
                    days = 0
                } else {
                    days = vm.prefs.biometricDaysLast.coerceIn(1, 30)
                }
                vm.prefs.biometricDays = days
            }
            if (days > 0) {
                Text(T("Hoofdwachtwoord vragen na ", "Ask master password after ") + days + T(" dagen", " days"))
                Slider(days.toFloat(), { days = it.toInt().coerceAtLeast(1); vm.prefs.biometricDays = days },
                    valueRange = 1f..30f, steps = 28)
            }
            val look by Look.state.collectAsState()
            SettingSwitch(T("Schermafbeeldingen en schermopnames toestaan", "Allow screenshots and screen recording"), look.allowScreenshots,
                T("Uit: niemand kan het scherm van NVict Pass vastleggen, ook geen andere apps, en in de lijst met recente apps blijft het leeg.",
                    "Off: nobody can capture the NVict Pass screen, not even other apps, and it stays blank in the recent apps list.")) { allow ->
                Look.update { copy(allowScreenshots = allow) }
            }
            SettingSwitch(T("Scherm aan houden bij een getoond wachtwoord", "Keep the screen on while a password is shown"), look.keepScreenOn,
                T("Handig om een wachtwoord over te typen op een ander apparaat.", "Handy for typing a password on another device.")) { on ->
                Look.update { copy(keepScreenOn = on) }
            }
            SettingSwitch(T("QR-code van een item tonen", "Show an item as a QR code"), look.qrCodes,
                T("Aan: bij elk item staat de knop 'QR-code tonen'. Daarmee komen de gebruikersnaam, het wachtwoord en andere " +
                    "velden naar keuze als QR-code in beeld, om met de camera van een andere telefoon te scannen. " +
                    "Iedereen die het scherm kan zien of fotograferen, kan de code lezen.",
                    "On: every item gets the 'Show QR code' button. It shows the username, password and other fields of your " +
                        "choice as a QR code, to scan with the camera of another phone. " +
                        "Anyone who can see or photograph the screen can read the code.")) { on ->
                Look.update { copy(qrCodes = on) }
            }
           }
           2 -> AppearanceSection()
           3 -> {
            SectionTitle(T("Deze database", "This database"))
            Text(state.vaultName, fontWeight = FontWeight.SemiBold)
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()
                .clickable { vm.setFavorite(state.vaultUri, !favorite) }) {
                Text(T("Favoriet op het beginscherm", "Favourite on the start screen"), modifier = Modifier.weight(1f))
                Switch(checked = favorite, onCheckedChange = { vm.setFavorite(state.vaultUri, it) })
            }
            OutlinedButton(onClick = vm::showChangePassword, modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.Key, null)
                Spacer(Modifier.width(8.dp))
                Text(T("Hoofdwachtwoord wijzigen", "Change master password"))
            }
            OutlinedButton(onClick = {
                val activity = context as? Activity ?: return@OutlinedButton
                val recent = state.recent.firstOrNull { it.uri == state.vaultUri }
                val uri = Uri.parse(state.vaultUri)
                val location = Vault.displayName(context, uri) + " (" + (uri.authority ?: "") + ")"
                val keyName = recent?.keyfileUri?.takeIf { it.isNotEmpty() }?.let { Vault.displayName(context, Uri.parse(it)) }
                EmergencySheet.print(activity, EmergencySheet.html(state.vaultName, location, keyName, null))
            }, modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.Print, null)
                Spacer(Modifier.width(8.dp))
                Text(T("Noodblad afdrukken", "Print emergency sheet"))
            }
            OutlinedButton(onClick = { importLauncher.launch(arrayOf("text/*", "application/csv", "application/vnd.ms-excel", "application/octet-stream")) },
                modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.FileDownload, null)
                Spacer(Modifier.width(8.dp))
                Text(T("Importeren uit CSV (Chrome, Edge, Firefox, Bitwarden…)", "Import from CSV (Chrome, Edge, Firefox, Bitwarden…)"))
            }
            OutlinedButton(onClick = { confirmExport = true }, modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.FileUpload, null)
                Spacer(Modifier.width(8.dp))
                Text(T("Exporteren naar CSV", "Export to CSV"))
            }
            HorizontalDivider(Modifier.padding(vertical = 8.dp))
            SectionTitle(T("Alle databases: automatische back-up", "All databases: automatic backup"),
                T("Na elke wijziging een kopie van de database in een map naar keuze (bijvoorbeeld in de app van je NAS of cloud). " +
                    "Eén bestand per dag, de laatste 10 blijven staan. Openen met hetzelfde hoofdwachtwoord.",
                    "After every change a copy of the database in a folder of your choice (for example in your NAS or cloud app). " +
                        "One file per day, the last 10 are kept. Open with the same master password."))
            if (backupFolder.isNotEmpty()) {
                val at = vm.prefs.autoBackupAt
                val err = vm.prefs.autoBackupError
                Text(
                    if (err.isNotEmpty()) T("Laatste poging mislukt: ", "Last attempt failed: ") + err
                    else if (at > 0) T("Laatste back-up: ", "Last backup: ") + formatDayTime(java.time.Instant.ofEpochMilli(at))
                    else T("Aan", "On"),
                    color = if (err.isNotEmpty()) MaterialTheme.colorScheme.error else NVictColors.Success,
                )
                Text(Uri.parse(backupFolder).lastPathSegment ?: backupFolder, style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { folderLauncher.launch(null) }) {
                    Text(if (backupFolder.isEmpty()) T("Map kiezen en aanzetten", "Choose folder and turn on") else T("Andere map", "Other folder"))
                }
                if (backupFolder.isNotEmpty()) TextButton(onClick = { vm.setAutoBackupFolder(null); backupFolder = "" }) { Text(T("Uitzetten", "Turn off")) }
            }
           }
           else -> {
            Text("NVict Pass ${nl.nvict.pass.BuildConfig.VERSION_NAME}", fontWeight = FontWeight.SemiBold)
            Text("Open source (GPL-3.0) · www.nvict.nl", color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row {
                TextButton(onClick = { openUrl(context, LEGAL_URL + "privacy.html") }) {
                    Text(T("Privacyverklaring", "Privacy statement"))
                }
                TextButton(onClick = { openUrl(context, LEGAL_URL + "disclaimer.html") }) { Text("Disclaimer") }
            }
           }
          }
        }
      }
    }
    if (confirmExport) {
        AlertDialog(
            onDismissRequest = { confirmExport = false },
            title = { Text(T("Exporteren naar CSV", "Export to CSV")) },
            text = { Text(T("Het CSV-bestand bevat al je wachtwoorden zonder versleuteling. Iedereen die het bestand kan openen, kan ze lezen. " +
                "Bewaar het niet in een cloudmap en verwijder het zodra je het niet meer nodig hebt.",
                "The CSV file contains all your passwords without encryption. Anyone who can open the file can read them. " +
                "Do not keep it in a cloud folder and delete it as soon as you no longer need it.")) },
            confirmButton = { TextButton(onClick = { confirmExport = false; exportLauncher.launch("${state.vaultName} export.csv") }) {
                Text(T("Doorgaan", "Continue")) } },
            dismissButton = { TextButton(onClick = { confirmExport = false }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
}


private const val LEGAL_URL = "https://www.nvict.nl/software/NVict_Pass/"

@Composable
internal fun SectionTitle(text: String, info: String = "") {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(text, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary,
            fontWeight = FontWeight.SemiBold)
        if (info.isNotEmpty()) InfoButton(text, info)
    }
}

/** Uitleg achter een i-symbool: pas zichtbaar na een tik. */
@Composable
internal fun InfoButton(title: String, text: String) {
    var open by remember { mutableStateOf(false) }
    IconButton(onClick = { open = true }, modifier = Modifier.size(36.dp)) {
        Icon(Icons.Outlined.Info, T("Uitleg", "Explanation"), tint = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.size(20.dp))
    }
    if (open) {
        AlertDialog(
            onDismissRequest = { open = false },
            title = { Text(title) },
            text = { Text(text) },
            confirmButton = { TextButton(onClick = { open = false }) { Text(T("Sluiten", "Close")) } },
        )
    }
}

/** Schakelaar met de uitleg achter een i-symbool. */
@Composable
internal fun SettingSwitch(title: String, checked: Boolean, info: String = "", onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(title, modifier = Modifier.weight(1f))
        if (info.isNotEmpty()) InfoButton(title, info)
        Switch(checked = checked, onCheckedChange = onChange)
    }
}

/** Eén keer na de installatie: aanbieden om de invuldienst aan te zetten. */
@Composable
private fun AutofillOffer(prefs: nl.nvict.pass.data.Prefs) {
    val context = LocalContext.current
    var show by remember { mutableStateOf(!prefs.autofillOffered && !AutofillSetup.isEnabled(context)) }
    if (!show) return
    fun done() {
        prefs.autofillOffered = true
        show = false
    }
    AlertDialog(
        onDismissRequest = { done() },
        title = { Text(T("Inloggegevens invullen", "Fill in login details")) },
        text = { Text(T("NVict Pass kan inlogvelden in apps en browsers voor je invullen en nieuwe inloggegevens opslaan. " +
            "Zet daarvoor NVict Pass aan als invuldienst. Je kunt dit later ook doen bij Instellingen.",
            "NVict Pass can fill login fields in apps and browsers for you and save new login details. " +
                "To do so, turn on NVict Pass as autofill service. You can also do this later in Settings.")) },
        confirmButton = { TextButton(onClick = { done(); AutofillSetup.request(context) }) { Text(T("Inschakelen", "Turn on")) } },
        dismissButton = { TextButton(onClick = { done() }) { Text(T("Niet nu", "Not now")) } },
    )
}

// ------------------------------------------------------------------ hoofdwachtwoord wijzigen

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ChangePasswordScreen(vm: MainViewModel, state: UiState) {
    val context = LocalContext.current
    var current by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var repeat by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    BackHandler { vm.showSettings() }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(T("Hoofdwachtwoord wijzigen", "Change master password")) },
                navigationIcon = { IconButton(onClick = vm::showSettings) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
            )
        },
    ) { padding ->
        Column(
            Modifier.padding(padding).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (state.passwordChanged) {
                Notice(T("Het hoofdwachtwoord is gewijzigd. Op je andere apparaten vraagt NVict Pass de volgende keer het nieuwe wachtwoord. " +
                    "Schrijf het nieuwe wachtwoord op een nieuw noodblad en vernietig het oude.",
                    "The master password has been changed. On your other devices NVict Pass will ask for the new password next time. " +
                        "Write the new password on a new emergency sheet and destroy the old one."), NVictColors.Success)
                Button(onClick = {
                    val activity = context as? Activity ?: return@Button
                    val recent = state.recent.firstOrNull { it.uri == state.vaultUri }
                    val uri = Uri.parse(state.vaultUri)
                    val location = Vault.displayName(context, uri) + " (" + (uri.authority ?: "") + ")"
                    val keyName = recent?.keyfileUri?.takeIf { it.isNotEmpty() }?.let { Vault.displayName(context, Uri.parse(it)) }
                    EmergencySheet.print(activity, EmergencySheet.html(state.vaultName, location, keyName, null))
                }, modifier = Modifier.fillMaxWidth()) { Text(T("Nieuw noodblad afdrukken", "Print new emergency sheet")) }
                OutlinedButton(onClick = vm::showEntries, modifier = Modifier.fillMaxWidth()) { Text(T("Klaar", "Done")) }
                return@Column
            }
            Notice(T("Het sleutelbestand (als je dat gebruikt) blijft hetzelfde. Er is geen 'wachtwoord vergeten': " +
                "schrijf het nieuwe wachtwoord daarna op een nieuw noodblad.",
                "The key file (if you use one) stays the same. There is no 'forgot password': " +
                    "write the new password on a new emergency sheet afterwards."))
            PasswordField(current, { current = it; error = "" }, T("Huidig hoofdwachtwoord", "Current master password"))
            PasswordField(password, { password = it; error = "" }, T("Nieuw hoofdwachtwoord", "New master password"))
            StrengthMeter(password)
            PasswordField(repeat, { repeat = it; error = "" }, T("Herhaal het nieuwe hoofdwachtwoord", "Repeat the new master password"))
            ErrorText(error.ifEmpty { state.error })
            Button(onClick = {
                error = when {
                    password != repeat -> T("De twee nieuwe wachtwoorden zijn niet gelijk.", "The two new passwords do not match.")
                    password == current -> T("Het nieuwe wachtwoord is gelijk aan het huidige.", "The new password is the same as the current one.")
                    Strength.score(password) < Strength.MASTER_MIN -> T("Dit wachtwoord is te zwak. Kies een langer wachtwoord (minimaal 'Sterk').",
                        "This password is too weak. Choose a longer password (at least 'Strong').")
                    else -> ""
                }
                if (error.isEmpty()) vm.changePassword(current, password)
            }, enabled = !state.busy && current.isNotEmpty() && password.isNotEmpty(), modifier = Modifier.fillMaxWidth()) {
                Text(T("Wijzigen", "Change"))
            }
        }
    }
}
