package nl.nvict.pass.ui

import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.CallMerge
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AttachFile
import androidx.compose.material.icons.filled.Autorenew
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.CreateNewFolder
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import nl.nvict.pass.data.NewAttachment
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import nl.nvict.pass.data.CustomField
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.Generator
import nl.nvict.pass.data.GroupItem
import nl.nvict.pass.data.SecretApp
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.T
import java.util.Locale
import java.util.UUID
import nl.nvict.pass.data.Health
import nl.nvict.pass.data.Expiry
import java.time.Instant
import java.time.ZonedDateTime
import java.time.ZoneId
import java.time.ZoneOffset
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.AssistChip
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Switch
import androidx.compose.material3.Surface
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.imePadding
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.HealthAndSafety
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.automirrored.filled.Sort
import androidx.compose.material.icons.automirrored.filled.Label
import androidx.compose.material.icons.filled.Password
import androidx.compose.material.icons.filled.QrCode2
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material.icons.filled.Settings

// ------------------------------------------------------------------ lijst met groepen en items

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun EntriesScreen(vm: MainViewModel, state: UiState, onCopy: (String, String) -> Int) {
    val context = LocalContext.current
    var query by rememberSaveable { mutableStateOf("") }
    var menu by remember { mutableStateOf(false) }
    var generator by remember { mutableStateOf(false) }
    var newGroup by remember { mutableStateOf(false) }
    var groupMenu by remember { mutableStateOf<GroupItem?>(null) }
    var renaming by remember { mutableStateOf<GroupItem?>(null) }
    var moving by remember { mutableStateOf<GroupItem?>(null) }
    var confirmGroupDelete by remember { mutableStateOf<GroupItem?>(null) }
    var coloring by remember { mutableStateOf<GroupItem?>(null) }
    var sorting by remember { mutableStateOf(false) }
    val mergeLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { picked ->
        picked?.let(vm::mergeChosen)
    }
    var tag by rememberSaveable { mutableStateOf("") }
    val look = LocalAppearance.current
    val allTags = remember(state.entries) {
        state.entries.flatMap { it.tags }.distinctBy { it.lowercase(Locale.ROOT) }.sortedBy { it.lowercase(Locale.ROOT) }
    }
    if (tag.isNotEmpty() && allTags.none { it.equals(tag, ignoreCase = true) }) tag = ""
    val groupColors = remember(state.groups) { state.groups.associate { it.uuid to parseColor(it.color) } }
    val expiring = remember(state.entries) { state.entries.count { Health.expiry(it) != Health.Expiry.NONE } }

    val root = state.groups.firstOrNull { it.parent == null }
    val currentId = state.currentGroup ?: root?.uuid
    val current = state.groups.firstOrNull { it.uuid == currentId }
    val q = query.trim().lowercase(Locale.ROOT)
    val searching = q.isNotEmpty() || tag.isNotEmpty()
    val subgroups = if (searching) emptyList() else state.groups.filter { it.parent == currentId }
        .sortedBy { it.name.lowercase(Locale.ROOT) }
    val found = if (searching) {
        state.entries.filter { e ->
            (q.isEmpty() || e.title.lowercase(Locale.ROOT).contains(q) || e.username.lowercase(Locale.ROOT).contains(q) ||
                e.url.lowercase(Locale.ROOT).contains(q) || e.notes.lowercase(Locale.ROOT).contains(q) ||
                e.tags.any { it.lowercase(Locale.ROOT).contains(q) } ||
                e.fields.any { !it.protected && it.value.lowercase(Locale.ROOT).contains(q) }) &&
                (tag.isEmpty() || e.tags.any { it.equals(tag, ignoreCase = true) })
        }
    } else {
        state.entries.filter { it.groupUuid == currentId }
    }
    val items = ordered(found, look, state.usedAt)
    // Zoeken vindt ook mappen (zoals op Windows); tik = map openen
    val foundGroups = if (q.isEmpty()) emptyList() else state.groups
        .filter { it.parent != null && it.name.lowercase(Locale.ROOT).contains(q) }
        .sortedBy { it.path.lowercase(Locale.ROOT) }

    BackHandler { if (searching) { query = ""; tag = "" } else if (!vm.groupUp()) vm.lockVault() }
    state.merge?.let { MergeDialogs(vm, it) }

    fun copy(value: String, what: String) = copyWithToast(context, onCopy, value, what)

    Scaffold(
        topBar = {
          Column {
            TopAppBar(
                title = { Text(state.vaultName, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                actions = {
                    LockButton(vm)
                    Box {
                        IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, T("Menu", "Menu")) }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                            DropdownMenuItem(text = { Text(T("Nieuwe groep", "New group")) },
                                leadingIcon = { Icon(Icons.Default.CreateNewFolder, null) },
                                onClick = { menu = false; newGroup = true })
                            DropdownMenuItem(text = { Text(T("Database openen of maken…", "Open or create a database…")) },
                                leadingIcon = { Icon(Icons.Default.Add, null) },
                                onClick = { menu = false; vm.showStart() })
                            DropdownMenuItem(text = { Text(T("Sorteren", "Sort")) },
                                leadingIcon = { Icon(Icons.AutoMirrored.Filled.Sort, null) },
                                onClick = { menu = false; sorting = true })
                            DropdownMenuItem(text = { Text(T("Wachtwoordcontrole", "Password check")) },
                                leadingIcon = { Icon(Icons.Default.HealthAndSafety, null) },
                                onClick = { menu = false; vm.showHealth() })
                            DropdownMenuItem(
                                text = { Text(T("Prullenbak", "Recycle bin") + if (state.trash.isNotEmpty()) " (${state.trash.size})" else "") },
                                leadingIcon = { Icon(Icons.Default.Delete, null) },
                                onClick = { menu = false; vm.showTrash() })
                            DropdownMenuItem(text = { Text(T("Wachtwoordgenerator", "Password generator")) },
                                leadingIcon = { Icon(Icons.Default.Password, null) },
                                onClick = { menu = false; generator = true })
                            DropdownMenuItem(text = { Text(T("Nu synchroniseren", "Sync now")) },
                                leadingIcon = { Icon(Icons.Default.Sync, null) },
                                onClick = { menu = false; vm.refresh(showResult = true) })
                            DropdownMenuItem(text = { Text(T("Samenvoegen met ander bestand…", "Merge with another file…")) },
                                leadingIcon = { Icon(Icons.AutoMirrored.Filled.CallMerge, null) },
                                onClick = { menu = false; mergeLauncher.launch(arrayOf("*/*")) })
                            DropdownMenuItem(text = { Text(T("Instellingen", "Settings")) },
                                leadingIcon = { Icon(Icons.Default.Settings, null) },
                                onClick = { menu = false; vm.showSettings() })
                        }
                    }
                },
            )
            DatabaseTabs(vm, state)
          }
        },
        floatingActionButton = {
            FloatingActionButton(onClick = { vm.showEdit(null) }) { Icon(Icons.Default.Add, T("Nieuw item", "New item")) }
        },
    ) { padding ->
        Column(Modifier.padding(padding).fillMaxSize()) {
            OutlinedTextField(
                value = query, onValueChange = { query = it },
                placeholder = { Text(T("Zoeken in items en mappen…", "Search items and folders…")) },
                leadingIcon = { Icon(Icons.Default.Search, null) },
                trailingIcon = { if (searching) IconButton(onClick = { query = "" }) { Icon(Icons.Default.Close, null) } },
                singleLine = true,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
            )
            if (allTags.isNotEmpty()) {
                LazyRow(
                    contentPadding = PaddingValues(horizontal = 16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(allTags, key = { "t$it" }) { t ->
                        val on = t.equals(tag, ignoreCase = true)
                        FilterChip(selected = on, onClick = { tag = if (on) "" else t },
                            label = { Text(t) }, leadingIcon = { Icon(Icons.AutoMirrored.Filled.Label, null, Modifier.size(16.dp)) })
                    }
                }
            }
            if (expiring > 0) {
                Card(
                    Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp).clickable { vm.showHealth() },
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer),
                ) {
                    Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Warning, null, tint = MaterialTheme.colorScheme.onErrorContainer)
                        Spacer(Modifier.width(10.dp))
                        Text(T("$expiring wachtwoord(en) verlopen of verlopen binnenkort. Tik om te bekijken.",
                            "$expiring password(s) expired or expiring soon. Tap to view."),
                            color = MaterialTheme.colorScheme.onErrorContainer, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            if (!searching) Breadcrumb(state.groups, currentId, root?.uuid, onOpen = { vm.openGroup(if (it == root?.uuid) null else it) })
            LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = PaddingValues(start = 12.dp, end = 12.dp, top = 4.dp, bottom = 88.dp),
                verticalArrangement = Arrangement.spacedBy(listSpacing().dp),
            ) {
                items(subgroups, key = { "g" + it.uuid }) { group ->
                    GroupCard(group, onClick = { vm.openGroup(group.uuid) }, onMenu = { groupMenu = group })
                }
                items(foundGroups, key = { "f" + it.uuid }) { group ->
                    GroupCard(group, onClick = { query = ""; tag = ""; vm.openGroup(group.uuid) }, onMenu = { groupMenu = group },
                        subtitle = group.path.substringBeforeLast(" / ", "").ifEmpty { T("Alles", "All") } + " · " + countText(group))
                }
                if ((subgroups.isNotEmpty() || foundGroups.isNotEmpty()) && items.isNotEmpty()) {
                    item(key = "divider") { Spacer(Modifier.height(6.dp)) }
                }
                items(items, key = { "e" + it.uuid }) { item ->
                    EntryCard(item, showGroup = searching, groupColor = item.groupUuid?.let { groupColors[it] },
                        onClick = { vm.showDetail(item.uuid) },
                        onCopy = { vm.markUsed(item.uuid); copy(item.password, T("Wachtwoord", "Password")) })
                }
                if (subgroups.isEmpty() && foundGroups.isEmpty() && items.isEmpty()) {
                    item(key = "empty") {
                        Text(
                            when {
                                searching -> T("Niets gevonden.", "Nothing found.")
                                state.entries.isEmpty() -> T("Nog geen items. Tik op + om je eerste wachtwoord toe te voegen.",
                                    "No items yet. Tap + to add your first password.")
                                else -> T("Deze groep is leeg.", "This group is empty.")
                            },
                            modifier = Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        }
    }

    groupMenu?.let { group ->
        AlertDialog(
            onDismissRequest = { groupMenu = null },
            title = { Text(group.name) },
            text = {
                Column {
                    ActionRow(Icons.Default.Edit, T("Naam wijzigen", "Rename")) { groupMenu = null; renaming = group }
                    ActionRow(Icons.Default.Folder, T("Verplaatsen naar groep…", "Move to group…")) { groupMenu = null; moving = group }
                    ActionRow(Icons.Default.Palette, T("Kleur…", "Colour…")) { groupMenu = null; coloring = group }
                    ActionRow(Icons.Default.Delete, T("Verwijderen", "Delete")) { groupMenu = null; confirmGroupDelete = group }
                }
            },
            confirmButton = { TextButton(onClick = { groupMenu = null }) { Text(T("Sluiten", "Close")) } },
        )
    }
    if (newGroup) NameDialog(T("Nieuwe groep", "New group") + (current?.takeIf { it.parent != null }?.let { " in ${it.name}" } ?: ""), "",
        onClose = { newGroup = false }) { vm.addGroup(it); newGroup = false }
    renaming?.let { group ->
        NameDialog(T("Naam wijzigen", "Rename"), group.name, onClose = { renaming = null }) { vm.renameGroup(group.uuid, it); renaming = null }
    }
    moving?.let { group ->
        GroupPicker(T("Verplaatsen naar", "Move to"), state.groups.filter { it.parent == null || (it.path != group.path && !it.path.startsWith(group.path + " / ")) },
            selected = group.parent, onClose = { moving = null }) { target -> vm.moveGroup(group.uuid, target); moving = null }
    }
    confirmGroupDelete?.let { group ->
        AlertDialog(
            onDismissRequest = { confirmGroupDelete = null },
            title = { Text(T("Groep verwijderen?", "Delete group?")) },
            text = { Text(T("'${group.name}' met alles erin naar de prullenbak verplaatsen? Terugzetten kan via Menu › Prullenbak.",
                "Move '${group.name}' with everything in it to the recycle bin? You can restore it via Menu › Recycle bin.")) },
            confirmButton = { TextButton(onClick = { confirmGroupDelete = null; vm.deleteGroup(group.uuid) }) { Text(T("Verwijderen", "Delete")) } },
            dismissButton = { TextButton(onClick = { confirmGroupDelete = null }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
    coloring?.let { group ->
        GroupColorDialog(group.color, onPick = { vm.setGroupColor(group.uuid, it); coloring = null }, onClose = { coloring = null })
    }
    if (sorting) SortDialog(look.sort, onClose = { sorting = false })
    if (generator) GeneratorDialog(onClose = { generator = false }, onUse = null, onCopy = { copy(it, T("Wachtwoord", "Password")) })
}

/** Pad van de huidige groep: Hoofdgroep › Werk › Klanten (elk deel tikbaar). */
@Composable
private fun Breadcrumb(groups: List<GroupItem>, current: UUID?, root: UUID?, onOpen: (UUID) -> Unit) {
    val chain = mutableListOf<GroupItem>()
    var cursor = groups.firstOrNull { it.uuid == current }
    while (cursor != null) {
        chain.add(0, cursor)
        cursor = groups.firstOrNull { it.uuid == cursor!!.parent }
    }
    if (chain.size <= 1) return
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        chain.forEachIndexed { index, group ->
            if (index > 0) Icon(Icons.Default.ChevronRight, null, modifier = Modifier.size(18.dp),
                tint = MaterialTheme.colorScheme.onSurfaceVariant)
            val last = index == chain.lastIndex
            Row(
                Modifier.clip(RoundedCornerShape(8.dp)).clickable(enabled = !last) { onOpen(group.uuid) }
                    .padding(horizontal = 6.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (group.uuid == root) Icon(Icons.Default.Home, null, modifier = Modifier.size(18.dp).padding(end = 2.dp),
                    tint = MaterialTheme.colorScheme.primary)
                Text(
                    if (group.uuid == root) T("Alles", "All") else group.name,
                    fontWeight = if (last) FontWeight.SemiBold else FontWeight.Normal,
                    color = if (last) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.primary,
                    maxLines = 1,
                )
            }
        }
    }
}

@Composable
private fun GroupCard(group: GroupItem, onClick: () -> Unit, onMenu: () -> Unit, subtitle: String? = null) {
    Card(
        Modifier.fillMaxWidth().clickable(onClick = onClick),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.55f)),
        shape = RoundedCornerShape(14.dp),
    ) {
        ListItem(
            colors = ListItemDefaults.colors(containerColor = Color.Transparent),
            leadingContent = {
                val keepass = groupIconOrNull(group)
                if (keepass != null) keepass() else Box(Modifier.size(40.dp).clip(RoundedCornerShape(10.dp))
                    .background(parseColor(group.color) ?: NVictColors.Purple),
                    contentAlignment = Alignment.Center) {
                    Icon(Icons.Default.Folder, null, tint = Color.White)
                }
            },
            headlineContent = { Text(group.name, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis) },
            supportingContent = {
                Text(subtitle ?: countText(group), color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
            },
            trailingContent = {
                IconButton(onClick = onMenu) { Icon(Icons.Default.MoreVert, T("Groep", "Group")) }
            },
        )
    }
}

private fun countText(group: GroupItem): String {
    val parts = mutableListOf<String>()
    if (group.groupCount > 0) parts += if (group.groupCount == 1) T("1 groep", "1 group") else T("${group.groupCount} groepen", "${group.groupCount} groups")
    parts += if (group.entryCount == 1) T("1 item", "1 item") else T("${group.entryCount} items", "${group.entryCount} items")
    return parts.joinToString(" · ")
}

private val AVATAR_COLORS = listOf(
    Color(0xFF10A2DD), Color(0xFF8559A5), Color(0xFF28A745), Color(0xFFE67E22),
    Color(0xFFD13438), Color(0xFF00897B), Color(0xFF3F51B5), Color(0xFFC2185B),
)

/** Gekleurd rondje met de eerste letter: zo is elk item in één oogopslag te herkennen. */
@Composable
internal fun Avatar(title: String, size: Int = 42) {
    val letter = title.trim().firstOrNull { it.isLetterOrDigit() }?.uppercaseChar()?.toString() ?: "?"
    val color = AVATAR_COLORS[Math.floorMod(title.trim().lowercase(Locale.ROOT).hashCode(), AVATAR_COLORS.size)]
    Box(Modifier.size(size.dp).clip(CircleShape).background(color), contentAlignment = Alignment.Center) {
        Text(letter, color = Color.White, fontWeight = FontWeight.Bold, fontSize = (size * 0.45).sp)
    }
}

/** Ruimte tussen de kaarten in de lijst, volgens de gekozen dichtheid. */
@Composable
private fun listSpacing(): Int = when (LocalAppearance.current.density) {
    "compact" -> 3
    "comfortable" -> 10
    else -> 6
}

@Composable
private fun EntryCard(item: EntryItem, showGroup: Boolean, groupColor: Color?, onClick: () -> Unit, onCopy: () -> Unit) {
    val look = LocalAppearance.current
    val (iconSize, vertical) = when (look.density) {
        "compact" -> 32 to 6
        "comfortable" -> 50 to 16
        else -> 42 to 11
    }
    val sub = when (look.details) {
        "username" -> item.username
        "website" -> hostOf(item.url)
        "none" -> ""
        else -> listOf(item.username, hostOf(item.url)).filter { it.isNotBlank() }.joinToString("  ·  ")
    }
    Card(
        Modifier.fillMaxWidth().clickable(onClick = onClick),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
        shape = RoundedCornerShape(if (look.density == "compact") 10.dp else 14.dp),
    ) {
        val expiry = Health.expiry(item)
        Row(
            Modifier.fillMaxWidth().height(IntrinsicSize.Min),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(Modifier.width(4.dp).fillMaxHeight().background(groupColor ?: Color.Transparent))
        Row(
            Modifier.weight(1f).padding(start = 10.dp, end = 4.dp, top = vertical.dp, bottom = vertical.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            EntryIcon(item, iconSize)
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    if (item.favorite) Icon(Icons.Default.Star, T("Vastgezet", "Pinned"), Modifier.size(16.dp).padding(end = 2.dp),
                        tint = NVictColors.Warning)
                    if (expiry == Health.Expiry.EXPIRED) Icon(Icons.Default.Warning, T("Verlopen", "Expired"),
                        Modifier.size(16.dp).padding(end = 2.dp), tint = MaterialTheme.colorScheme.error)
                    Text(item.title.ifBlank { T("(zonder titel)", "(untitled)") }, fontWeight = FontWeight.SemiBold,
                        style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        color = if (expiry == Health.Expiry.EXPIRED) MaterialTheme.colorScheme.error else Color.Unspecified)
                }
                if (sub.isNotBlank()) Text(sub, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (showGroup && item.groupPath.isNotEmpty()) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.Folder, null, modifier = Modifier.size(14.dp), tint = NVictColors.Purple)
                        Spacer(Modifier.width(4.dp))
                        Text(item.groupPath, style = MaterialTheme.typography.bodySmall, color = NVictColors.Purple,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
            if (item.attachments.isNotEmpty()) Icon(Icons.Default.AttachFile, null, modifier = Modifier.size(18.dp),
                tint = MaterialTheme.colorScheme.onSurfaceVariant)
            if (item.password.isNotEmpty()) {
                IconButton(onClick = onCopy) { Icon(Icons.Default.ContentCopy, T("Kopieer wachtwoord", "Copy password")) }
            } else {
                Spacer(Modifier.width(12.dp))
            }
        }
        }
    }
}

internal fun hostOf(url: String): String {
    if (url.isBlank()) return ""
    if (url.startsWith("androidapp://")) return url.removePrefix("androidapp://")
    val full = if (url.contains("://")) url else "https://$url"
    return Uri.parse(full).host?.removePrefix("www.") ?: url
}

private fun copyWithToast(context: android.content.Context, onCopy: (String, String) -> Int, value: String, what: String) {
    if (value.isEmpty()) return
    val seconds = onCopy(value, what)
    val text = if (seconds > 0) T("$what gekopieerd, wordt over $seconds s gewist.", "$what copied, cleared in $seconds s.")
    else T("$what gekopieerd.", "$what copied.")
    android.widget.Toast.makeText(context, text, android.widget.Toast.LENGTH_SHORT).show()
}

// ------------------------------------------------------------------ één item

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun DetailScreen(vm: MainViewModel, state: UiState, uuid: UUID, onCopy: (String, String) -> Int) {
    val context = LocalContext.current
    val item = state.entries.firstOrNull { it.uuid == uuid }
    var confirmDelete by remember { mutableStateOf(false) }
    var confirmPasskey by remember { mutableStateOf(false) }
    var showQr by remember { mutableStateOf(false) }
    var showShare by remember { mutableStateOf(false) }
    // Zonder de app NVict Secret op dit toestel is er geen knop
    val canShare = remember { SecretApp.installed(context) }
    var saving by remember { mutableStateOf<String?>(null) }
    val saveLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("*/*")) { target ->
        val name = saving
        if (target != null && name != null) vm.saveAttachment(uuid, name, target)
        saving = null
    }
    BackHandler { vm.showEntries() }
    if (item == null) {
        LaunchedEffect(uuid) { vm.showEntries() }
        return
    }
    fun copy(value: String, what: String) {
        vm.markUsed(uuid)
        copyWithToast(context, onCopy, value, what)
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(item.title, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = { IconButton(onClick = vm::showEntries) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
                actions = {
                    IconButton(onClick = { vm.setEntryFavorite(uuid, !item.favorite) }) {
                        Icon(if (item.favorite) Icons.Default.Star else Icons.Default.StarBorder,
                            if (item.favorite) T("Losmaken", "Unpin") else T("Vastzetten bovenaan", "Pin to the top"),
                            tint = if (item.favorite) NVictColors.Warning else LocalContentColor.current)
                    }
                    if (item.historyCount > 0) IconButton(onClick = { vm.showHistory(uuid) }) {
                        Icon(Icons.Default.History, T("Geschiedenis", "History"))
                    }
                    IconButton(onClick = { vm.showEdit(uuid) }) { Icon(Icons.Default.Edit, T("Bewerken", "Edit")) }
                    IconButton(onClick = { confirmDelete = true }) { Icon(Icons.Default.Delete, T("Verwijderen", "Delete")) }
                },
            )
        },
    ) { padding ->
        Column(
            Modifier.padding(padding).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                EntryIcon(item, 52)
                Spacer(Modifier.width(14.dp))
                Column {
                    Text(item.title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                    if (item.groupPath.isNotEmpty()) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Default.Folder, null, modifier = Modifier.size(16.dp), tint = NVictColors.Purple)
                            Spacer(Modifier.width(4.dp))
                            Text(item.groupPath, color = NVictColors.Purple, style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                }
            }
            if (item.tags.isNotEmpty()) {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    item.tags.forEach { t ->
                        AssistChip(onClick = {}, label = { Text(t) },
                            leadingIcon = { Icon(Icons.AutoMirrored.Filled.Label, null, Modifier.size(16.dp)) })
                    }
                }
            }
            item.expires?.let { at ->
                val state_ = Health.expiry(item)
                Text(
                    when (state_) {
                        Health.Expiry.EXPIRED -> T("⚠ Verlopen op ${formatDay(at)}: vervang dit wachtwoord", "⚠ Expired on ${formatDay(at)}: replace this password")
                        Health.Expiry.EXPIRING -> T("⚠ Verloopt op ${formatDay(at)}", "⚠ Expires on ${formatDay(at)}")
                        Health.Expiry.NONE -> T("Verloopt op ${formatDay(at)}", "Expires on ${formatDay(at)}")
                    },
                    color = when (state_) {
                        Health.Expiry.EXPIRED -> MaterialTheme.colorScheme.error
                        Health.Expiry.EXPIRING -> NVictColors.Warning
                        Health.Expiry.NONE -> MaterialTheme.colorScheme.onSurfaceVariant
                    },
                )
            }
            Spacer(Modifier.height(4.dp))
            if (item.username.isNotEmpty()) FieldCard(T("Gebruikersnaam", "Username"), item.username, secret = false,
                onCopy = { copy(item.username, T("Gebruikersnaam", "Username")) })
            if (item.password.isNotEmpty()) FieldCard(T("Wachtwoord", "Password"), item.password, secret = true,
                onCopy = { copy(item.password, T("Wachtwoord", "Password")) })
            if (item.url.isNotEmpty()) FieldCard(T("Website", "Website"), item.url, secret = false,
                onCopy = { copy(item.url, T("Website", "Website")) },
                extra = if (!item.url.startsWith("androidapp://")) {
                    { IconButton(onClick = { openUrl(context, item.url) }) { Icon(Icons.AutoMirrored.Filled.OpenInNew, T("Open website", "Open website")) } }
                } else null)
            item.fields.forEach { field ->
                FieldCard(field.name, field.value, secret = field.protected, onCopy = { copy(field.value, field.name) })
            }
            if (LocalAppearance.current.qrCodes && hasQrData(item)) {
                OutlinedButton(onClick = { vm.markUsed(uuid); showQr = true }, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Default.QrCode2, null)
                    Spacer(Modifier.width(8.dp))
                    Text(T("QR-code tonen", "Show QR code"))
                }
            }
            if (canShare && hasQrData(item)) {
                OutlinedButton(onClick = { vm.markUsed(uuid); showShare = true }, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.AutoMirrored.Filled.OpenInNew, null)
                    Spacer(Modifier.width(8.dp))
                    Text(T("Eenmalig delen", "Share once"))
                }
            }
            if (item.passkeyRp.isNotEmpty()) {
                Card(
                    Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                ) {
                    ListItem(
                        colors = ListItemDefaults.colors(containerColor = Color.Transparent),
                        leadingContent = { Icon(Icons.Default.Key, null, tint = MaterialTheme.colorScheme.primary) },
                        overlineContent = { Text(T("Passkey", "Passkey")) },
                        headlineContent = { Text(item.passkeyRp, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                        supportingContent = if (item.passkeyUser.isNotEmpty()) {
                            { Text(item.passkeyUser, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                        } else null,
                        trailingContent = {
                            IconButton(onClick = { confirmPasskey = true }) { Icon(Icons.Default.DeleteOutline, T("Passkey weghalen", "Remove passkey")) }
                        },
                    )
                }
            }
            if (item.notes.isNotEmpty()) FieldCard(T("Notities", "Notes"), item.notes, secret = false, multiline = true,
                onCopy = { copy(item.notes, T("Notities", "Notes")) })
            if (item.attachments.isNotEmpty()) {
                SectionTitle(T("Bijlagen", "Attachments"))
                item.attachments.forEach { att ->
                    Card(
                        Modifier.fillMaxWidth().clickable { vm.openAttachment(uuid, att.name) { context.startActivity(it) } },
                        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                    ) {
                        ListItem(
                            colors = ListItemDefaults.colors(containerColor = Color.Transparent),
                            leadingContent = { Icon(Icons.Default.AttachFile, null, tint = MaterialTheme.colorScheme.primary) },
                            headlineContent = { Text(att.name, maxLines = 2, overflow = TextOverflow.Ellipsis) },
                            supportingContent = { Text(sizeText(att.size), color = MaterialTheme.colorScheme.onSurfaceVariant) },
                            trailingContent = {
                                IconButton(onClick = { saving = att.name; saveLauncher.launch(att.name) }) {
                                    Icon(Icons.Default.Download, T("Opslaan als…", "Save as…"))
                                }
                            },
                        )
                    }
                }
                Text(T("Tik om te openen met een andere app. De tijdelijke kopie wordt gewist bij het vergrendelen.",
                    "Tap to open with another app. The temporary copy is deleted when locking."),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
    if (showQr) QrDialog(item) { showQr = false }
    if (showShare) ShareOnceDialog(item) { showShare = false }
    if (confirmPasskey) {
        AlertDialog(
            onDismissRequest = { confirmPasskey = false },
            title = { Text(T("Passkey weghalen?", "Remove passkey?")) },
            text = { Text(T("Je kunt dan niet meer met deze passkey inloggen. De rest van het item blijft staan; de oude versie staat in de geschiedenis.",
                "You can then no longer sign in with this passkey. The rest of the item stays; the old version is kept in the history.")) },
            confirmButton = { TextButton(onClick = { confirmPasskey = false; vm.removePasskey(uuid) }) { Text(T("Weghalen", "Remove")) } },
            dismissButton = { TextButton(onClick = { confirmPasskey = false }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text(T("Verwijderen?", "Delete?")) },
            text = { Text(T("'${item.title}' naar de prullenbak verplaatsen? Terugzetten kan via Menu › Prullenbak.",
                "Move '${item.title}' to the recycle bin? You can restore it via Menu › Recycle bin.")) },
            confirmButton = { TextButton(onClick = { confirmDelete = false; vm.delete(uuid) }) { Text(T("Verwijderen", "Delete")) } },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
}

private fun sizeText(bytes: Int): String = when {
    bytes <= 0 -> ""
    bytes < 1024 -> "$bytes B"
    bytes < 1024 * 1024 -> String.format(Locale.ROOT, "%.0f KB", bytes / 1024.0)
    else -> String.format(Locale.ROOT, "%.1f MB", bytes / 1024.0 / 1024.0)
}

/** Eén veld met label, waarde (verborgen bij geheime velden) en kopieerknop. */
@Composable
private fun FieldCard(
    label: String, value: String, secret: Boolean, onCopy: () -> Unit,
    multiline: Boolean = false, extra: (@Composable () -> Unit)? = null,
) {
    var visible by remember(label, value) { mutableStateOf(!secret) }
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
        shape = RoundedCornerShape(12.dp),
    ) {
        Row(Modifier.padding(start = 14.dp, top = 8.dp, bottom = 8.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                if (secret && visible) KeepScreenOnWhileShown()
                Text(
                    when {
                        !visible -> AnnotatedString("•".repeat(value.length.coerceIn(8, 16)))
                        secret && LocalAppearance.current.readable -> readablePassword(value)
                        else -> AnnotatedString(value)
                    },
                    fontFamily = if (secret) FontFamily.Monospace else FontFamily.Default,
                    maxLines = if (multiline) Int.MAX_VALUE else 3, overflow = TextOverflow.Ellipsis,
                )
            }
            if (secret) IconButton(onClick = { visible = !visible }) {
                Icon(if (visible) Icons.Default.VisibilityOff else Icons.Default.Visibility, T("Tonen of verbergen", "Show or hide"))
            }
            extra?.invoke()
            IconButton(onClick = onCopy) { Icon(Icons.Default.ContentCopy, T("Kopiëren", "Copy")) }
        }
    }
}

// ------------------------------------------------------------------ bewerken

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun EditScreen(vm: MainViewModel, state: UiState, uuid: UUID?) {
    val existing = remember(uuid) { uuid?.let(vm::entry) }
    var title by rememberSaveable { mutableStateOf(existing?.title ?: "") }
    var username by rememberSaveable { mutableStateOf(existing?.username ?: "") }
    var password by remember { mutableStateOf(existing?.password ?: Generator.generate()) }
    var url by rememberSaveable { mutableStateOf(existing?.url ?: "") }
    var notes by rememberSaveable { mutableStateOf(existing?.notes ?: "") }
    val fields = remember { mutableStateListOf<CustomField>().apply { addAll(existing?.fields ?: emptyList()) } }
    val root = state.groups.firstOrNull { it.parent == null }
    var group by remember { mutableStateOf(existing?.groupUuid ?: state.currentGroup ?: root?.uuid) }
    var pickingGroup by remember { mutableStateOf(false) }
    var editingField by remember { mutableStateOf<Int?>(null) }
    var icon by rememberSaveable { mutableStateOf<Int?>(null) }   // null = ongewijzigd
    var tagsText by rememberSaveable { mutableStateOf(existing?.tags?.joinToString(", ") ?: "") }
    var expires by rememberSaveable { mutableStateOf(existing?.expires?.toEpochMilli()) }
    var pickingDate by remember { mutableStateOf(false) }
    val knownTags = remember(state.entries) {
        state.entries.flatMap { it.tags }.distinctBy { it.lowercase(Locale.ROOT) }.sortedBy { it.lowercase(Locale.ROOT) }
    }
    var pickingIcon by remember { mutableStateOf(false) }
    // Bijlagen: bestaande (data = null) en nieuw gekozen bestanden; bewaard samen met Opslaan
    val attachments = remember { mutableStateListOf<EditAttachment>().apply {
        addAll(existing?.attachments?.map { EditAttachment(it.name, it.size, null) } ?: emptyList()) } }
    var attachmentsChanged by remember { mutableStateOf(false) }
    val attachLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { picked ->
        picked.forEach { uri ->
            vm.readAttachment(uri) { name, data ->
                // zelfde naam: "naam (2).ext", zoals op Windows
                var unique = name
                var n = 2
                val stem = name.substringBeforeLast('.', name)
                val ext = if (name.contains('.')) "." + name.substringAfterLast('.') else ""
                while (attachments.any { it.name.equals(unique, ignoreCase = true) }) unique = "$stem (${n++})$ext"
                attachments.add(EditAttachment(unique, data.size, data))
                attachmentsChanged = true
            }
        }
    }
    val showIcon = LocalAppearance.current.icons == "keepass"
    var error by remember { mutableStateOf("") }
    var generator by remember { mutableStateOf(false) }
    val back = { if (uuid != null) vm.showDetail(uuid) else vm.showEntries() }
    BackHandler { back() }
    /** Nieuw wachtwoord voor een (bijna) verlopen item: de vervaldatum schuift een jaar op (zichtbaar, aan te passen). */
    fun setPassword(value: String) {
        password = value
        val e = existing ?: return
        val original = e.expires ?: return
        val soon = Instant.now().plus(java.time.Duration.ofDays(Health.EXPIRING_DAYS))
        if (value != e.password && expires == original.toEpochMilli() && original.isBefore(soon)) {
            expires = ZonedDateTime.now().plusYears(1).withHour(23).withMinute(59).toInstant().toEpochMilli()
        }
    }

    fun saveNow() {
        val names = fields.map { it.name.trim() }
        error = when {
            title.isBlank() -> T("Geef het item een titel.", "Give the item a title.")
            names.size != names.toSet().size -> T("Twee extra velden hebben dezelfde naam.", "Two extra fields have the same name.")
            else -> ""
        }
        if (error.isEmpty()) {
            val fixedUrl = url.trim().let {
                if (it.isNotEmpty() && !it.contains("://") && !it.startsWith("androidapp:")) "https://$it" else it
            }
            vm.save(uuid, title.trim(), username.trim(), password, fixedUrl, notes,
                fields.map { it.copy(name = it.name.trim()) }, group, icon,
                tagsText.split(',').map { it.trim() }.filter { it.isNotEmpty() },
                Expiry(expires?.let { Instant.ofEpochMilli(it) }),
                if (attachmentsChanged || uuid == null) attachments.map { NewAttachment(it.name, it.data) } else null)
        }
    }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(if (uuid == null) T("Nieuw item", "New item") else T("Item bewerken", "Edit item")) },
                navigationIcon = { IconButton(onClick = back) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
                actions = {
                    IconButton(onClick = ::saveNow, enabled = !state.busy) { Icon(Icons.Default.Check, T("Opslaan", "Save")) }
                },
            )
        },
        bottomBar = {
            Surface(color = MaterialTheme.colorScheme.surface, tonalElevation = 3.dp) {
                Button(onClick = ::saveNow, enabled = !state.busy,
                    modifier = Modifier.fillMaxWidth().navigationBarsPadding().imePadding().padding(horizontal = 16.dp, vertical = 10.dp)) {
                    Text(T("Opslaan", "Save"))
                }
            }
        },
    ) { padding ->
        Column(
            Modifier.padding(padding).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (showIcon) {
                    Box(Modifier.clip(RoundedCornerShape(12.dp)).clickable { pickingIcon = true }.padding(top = 6.dp, end = 10.dp)) {
                        KeePassIcon(icon ?: existing?.icon ?: 0, if (icon == null) existing?.customIcon else null, 48)
                    }
                }
                OutlinedTextField(title, { title = it; error = "" }, label = { Text(T("Titel", "Title")) },
                    placeholder = { Text(T("Bijvoorbeeld: Bank, Gmail, Netflix", "For example: Bank, Gmail, Netflix")) },
                    singleLine = true, modifier = Modifier.weight(1f))
            }
            if (pickingIcon) {
                IconPickerDialog(icon ?: existing?.icon ?: 0, onPick = { icon = it; pickingIcon = false }, onDismiss = { pickingIcon = false })
            }
            OutlinedTextField(username, { username = it }, label = { Text(T("Gebruikersnaam", "Username")) },
                singleLine = true, modifier = Modifier.fillMaxWidth(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, autoCorrectEnabled = false))
            PasswordField(password, { setPassword(it) }, T("Wachtwoord", "Password"), trailingExtra = {
                IconButton(onClick = { generator = true }) { Icon(Icons.Default.Autorenew, T("Genereer", "Generate")) }
            })
            StrengthMeter(password)
            OutlinedTextField(url, { url = it }, label = { Text(T("Website", "Website")) }, singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, autoCorrectEnabled = false))
            val groupItem = state.groups.firstOrNull { it.uuid == group }
            OutlinedButton(onClick = { pickingGroup = true }, modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.Folder, null, tint = NVictColors.Purple)
                Spacer(Modifier.width(8.dp))
                Text(T("Groep: ", "Group: ") + (groupItem?.takeIf { it.parent != null }?.path ?: T("Alles (hoofdgroep)", "All (root group)")),
                    modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            OutlinedTextField(tagsText, { tagsText = it }, label = { Text(T("Labels", "Labels")) },
                placeholder = { Text(T("Bijvoorbeeld: werk, bank", "For example: work, bank")) },
                supportingText = { Text(T("Gescheiden door komma's", "Separated by commas")) },
                singleLine = true, modifier = Modifier.fillMaxWidth())
            val chosen = tagsText.split(',').map { it.trim().lowercase(Locale.ROOT) }.toSet()
            val suggestions = knownTags.filter { it.lowercase(Locale.ROOT) !in chosen }
            if (suggestions.isNotEmpty()) {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    suggestions.forEach { t ->
                        SuggestionChip(onClick = {
                            tagsText = (tagsText.split(',').map { it.trim() }.filter { it.isNotEmpty() } + t).joinToString(", ")
                        }, label = { Text("+ $t") })
                    }
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.weight(1f)) {
                    Text(T("Verloopt", "Expires"))
                    Text(expires?.let { formatDay(Instant.ofEpochMilli(it)) } ?: T("Nooit", "Never"),
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                if (expires != null) TextButton(onClick = { pickingDate = true }) { Text(T("Datum", "Date")) }
                Switch(checked = expires != null, onCheckedChange = { on ->
                    expires = if (on) ZonedDateTime.now().plusYears(1).withHour(23).withMinute(59).toInstant().toEpochMilli() else null
                })
            }
            if (expires != null) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf(3L to T("+3 mnd", "+3 mo"), 6L to T("+6 mnd", "+6 mo"), 12L to T("+1 jaar", "+1 yr")).forEach { (months, text) ->
                        SuggestionChip(onClick = {
                            expires = ZonedDateTime.now().plusMonths(months).withHour(23).withMinute(59).toInstant().toEpochMilli()
                        }, label = { Text(text) })
                    }
                }
            }
            OutlinedTextField(notes, { notes = it }, label = { Text(T("Notities", "Notes")) },
                modifier = Modifier.fillMaxWidth().heightIn(min = 96.dp))

            SectionTitle(T("Extra velden", "Extra fields"))
            fields.forEachIndexed { index, field ->
                Card(
                    Modifier.fillMaxWidth().clickable { editingField = index },
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                ) {
                    Row(Modifier.padding(start = 14.dp, top = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(field.name, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                            Text(if (field.protected) "••••••••" else field.value, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                        IconButton(onClick = { fields.removeAt(index) }) { Icon(Icons.Default.Delete, T("Veld verwijderen", "Remove field")) }
                    }
                }
            }
            TextButton(onClick = { editingField = -1 }) {
                Icon(Icons.Default.Add, null)
                Spacer(Modifier.width(6.dp))
                Text(T("Veld toevoegen", "Add field"))
            }
            SectionTitle(T("Bijlagen", "Attachments"))
            attachments.forEachIndexed { index, att ->
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Default.AttachFile, null, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(att.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(sizeText(att.size) + if (att.data != null) T(" · nieuw", " · new") else "",
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    IconButton(onClick = { attachments.removeAt(index); attachmentsChanged = true }) {
                        Icon(Icons.Default.Delete, T("Bijlage verwijderen", "Remove attachment"))
                    }
                }
            }
            TextButton(onClick = { attachLauncher.launch(arrayOf("*/*")) }) {
                Icon(Icons.Default.Add, null)
                Spacer(Modifier.width(6.dp))
                Text(T("Bijlage toevoegen (max. 20 MB)", "Add attachment (max. 20 MB)"))
            }
            ErrorText(error.ifEmpty { state.error })
        }
    }
    if (pickingDate) {
        val picker = rememberDatePickerState(initialSelectedDateMillis = expires)
        DatePickerDialog(
            onDismissRequest = { pickingDate = false },
            confirmButton = {
                TextButton(onClick = {
                    picker.selectedDateMillis?.let { millis ->
                        // de datumkiezer geeft middernacht UTC; einde van die dag in de eigen tijdzone
                        val day = Instant.ofEpochMilli(millis).atZone(ZoneOffset.UTC).toLocalDate()
                        expires = day.atTime(23, 59).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
                    }
                    pickingDate = false
                }) { Text(T("OK", "OK")) }
            },
            dismissButton = { TextButton(onClick = { pickingDate = false }) { Text(T("Annuleren", "Cancel")) } },
        ) { DatePicker(state = picker) }
    }
    if (generator) GeneratorDialog(onClose = { generator = false }, onUse = { setPassword(it); generator = false }, onCopy = null)
    if (pickingGroup) GroupPicker(T("Groep kiezen", "Choose group"), state.groups, group,
        onClose = { pickingGroup = false }) { group = it; pickingGroup = false }
    editingField?.let { index ->
        FieldDialog(if (index >= 0) fields[index] else null, onClose = { editingField = null }) { field ->
            if (index >= 0) fields[index] = field else fields.add(field)
            editingField = null
        }
    }
}

@Composable
private fun FieldDialog(field: CustomField?, onClose: () -> Unit, onSave: (CustomField) -> Unit) {
    var name by remember { mutableStateOf(field?.name ?: "") }
    var value by remember { mutableStateOf(field?.value ?: "") }
    var protected by remember { mutableStateOf(field?.protected ?: false) }
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(if (field == null) T("Veld toevoegen", "Add field") else T("Veld bewerken", "Edit field")) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(name, { name = it }, label = { Text(T("Naam", "Name")) }, singleLine = true)
                OutlinedTextField(value, { value = it }, label = { Text(T("Waarde", "Value")) })
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.clickable { protected = !protected }) {
                    Checkbox(protected, { protected = it })
                    Text(T("Geheim (verborgen tonen)", "Secret (shown hidden)"))
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onSave(CustomField(name.trim(), value, protected)) }, enabled = name.isNotBlank()) {
                Text(T("OK", "OK"))
            }
        },
        dismissButton = { TextButton(onClick = onClose) { Text(T("Annuleren", "Cancel")) } },
    )
}

// ------------------------------------------------------------------ dialogen

@Composable
private fun NameDialog(title: String, initial: String, onClose: () -> Unit, onSave: (String) -> Unit) {
    var name by remember { mutableStateOf(initial) }
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(title) },
        text = { OutlinedTextField(name, { name = it }, label = { Text(T("Naam", "Name")) }, singleLine = true) },
        confirmButton = { TextButton(onClick = { onSave(name.trim()) }, enabled = name.isNotBlank()) { Text(T("OK", "OK")) } },
        dismissButton = { TextButton(onClick = onClose) { Text(T("Annuleren", "Cancel")) } },
    )
}

/** Lijst met alle groepen, ingesprongen per niveau. */
@Composable
internal fun GroupPicker(title: String, groups: List<GroupItem>, selected: UUID?, onClose: () -> Unit, onPick: (UUID) -> Unit) {
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(title) },
        text = {
            LazyColumn(Modifier.heightIn(max = 420.dp)) {
                items(groups, key = { it.uuid }) { group ->
                    Row(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp))
                            .background(if (group.uuid == selected) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
                            .clickable { onPick(group.uuid) }
                            .padding(start = (8 + group.depth * 18).dp, top = 10.dp, bottom = 10.dp, end = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(if (group.parent == null) Icons.Default.Home else Icons.Default.Folder, null,
                            tint = if (group.parent == null) MaterialTheme.colorScheme.primary else NVictColors.Purple,
                            modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Text(if (group.parent == null) T("Alles (hoofdgroep)", "All (root group)") else group.name, maxLines = 1,
                            overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text(T("Annuleren", "Cancel")) } },
    )
}

/** Naar een andere database: favorieten en recente, of een ander bestand kiezen. */
@Composable
internal fun ActionRow(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.width(16.dp))
        Text(text)
    }
}

internal fun openUrl(context: android.content.Context, url: String) {
    val full = if (url.contains("://")) url else "https://$url"
    val uri = Uri.parse(full)
    if (uri.scheme !in setOf("http", "https")) return
    try {
        context.startActivity(Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (_: Exception) {
    }
}

// ------------------------------------------------------------------ prullenbak

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun TrashScreen(vm: MainViewModel, state: UiState) {
    var confirmEmpty by remember { mutableStateOf(false) }
    var confirmPurge by remember { mutableStateOf<nl.nvict.pass.data.TrashItem?>(null) }
    BackHandler { vm.showEntries() }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(T("Prullenbak", "Recycle bin")) },
                navigationIcon = { IconButton(onClick = vm::showEntries) { Icon(Icons.AutoMirrored.Filled.ArrowBack, T("Terug", "Back")) } },
                actions = {
                    if (state.trash.isNotEmpty()) TextButton(onClick = { confirmEmpty = true }) { Text(T("Legen", "Empty")) }
                },
            )
        },
    ) { padding ->
        LazyColumn(
            Modifier.padding(padding).fillMaxSize(),
            contentPadding = PaddingValues(12.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            item(key = "uitleg") {
                Text(T("Verwijderde items en groepen staan hier tot je ze terugzet of de prullenbak leegt. " +
                    "Zo werkt het ook in KeePass en op je andere apparaten.",
                    "Deleted items and groups stay here until you restore them or empty the recycle bin. " +
                        "It works the same in KeePass and on your other devices."),
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(4.dp))
            }
            if (state.trash.isEmpty()) {
                item(key = "leeg") {
                    Text(T("De prullenbak is leeg.", "The recycle bin is empty."), modifier = Modifier.padding(16.dp),
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            items(state.trash, key = { it.uuid }) { item ->
                Card(
                    Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                    shape = RoundedCornerShape(14.dp),
                ) {
                    ListItem(
                        colors = ListItemDefaults.colors(containerColor = Color.Transparent),
                        leadingContent = {
                            if (item.isGroup) {
                                Box(Modifier.size(42.dp).clip(RoundedCornerShape(10.dp)).background(NVictColors.Purple),
                                    contentAlignment = Alignment.Center) { Icon(Icons.Default.Folder, null, tint = Color.White) }
                            } else {
                                Avatar(item.title)
                            }
                        },
                        headlineContent = { Text(item.title.ifBlank { T("(zonder titel)", "(untitled)") }, fontWeight = FontWeight.SemiBold,
                            maxLines = 1, overflow = TextOverflow.Ellipsis) },
                        supportingContent = { if (item.subtitle.isNotEmpty()) Text(item.subtitle, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                        trailingContent = {
                            Row {
                                TextButton(onClick = { vm.restore(item.uuid) }, enabled = !state.busy) { Text(T("Terugzetten", "Restore")) }
                                IconButton(onClick = { confirmPurge = item }) {
                                    Icon(Icons.Default.Delete, T("Definitief verwijderen", "Delete permanently"))
                                }
                            }
                        },
                    )
                }
            }
        }
    }
    if (confirmEmpty) {
        AlertDialog(
            onDismissRequest = { confirmEmpty = false },
            title = { Text(T("Prullenbak legen?", "Empty recycle bin?")) },
            text = { Text(T("Alles in de prullenbak wordt definitief verwijderd, ook op je andere apparaten. Dit kan niet ongedaan worden gemaakt.",
                "Everything in the recycle bin is permanently deleted, also on your other devices. This cannot be undone.")) },
            confirmButton = { TextButton(onClick = { confirmEmpty = false; vm.emptyTrash() }) { Text(T("Legen", "Empty")) } },
            dismissButton = { TextButton(onClick = { confirmEmpty = false }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
    confirmPurge?.let { item ->
        AlertDialog(
            onDismissRequest = { confirmPurge = null },
            title = { Text(T("Definitief verwijderen?", "Delete permanently?")) },
            text = { Text(T("'${item.title}' definitief verwijderen? Dit kan niet ongedaan worden gemaakt.",
                "Permanently delete '${item.title}'? This cannot be undone.")) },
            confirmButton = { TextButton(onClick = { confirmPurge = null; vm.purge(item.uuid) }) { Text(T("Verwijderen", "Delete")) } },
            dismissButton = { TextButton(onClick = { confirmPurge = null }) { Text(T("Annuleren", "Cancel")) } },
        )
    }
}

/** Bijlage in het venster Bewerken; [data] = null is een bestaande bijlage die blijft zoals hij is. */
internal class EditAttachment(val name: String, val size: Int, val data: ByteArray?)
