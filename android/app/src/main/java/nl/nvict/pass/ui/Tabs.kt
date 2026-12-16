package nl.nvict.pass.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.LockOpen
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ScrollableTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRowDefaults
import androidx.compose.material3.TabRowDefaults.tabIndicatorOffset
import androidx.compose.material3.Text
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
import nl.nvict.pass.data.T

/**
 * Tabbladen met de databases (zoals op Windows): elke database in een eigen tabblad, meerdere tegelijk open.
 * Tik op het tabblad vooraan voor Vergrendelen / Tabblad sluiten; + opent het beginscherm (openen of maken).
 */
@Composable
internal fun DatabaseTabs(vm: MainViewModel, state: UiState) {
    if (state.tabs.isEmpty()) return
    var menuFor by remember { mutableStateOf<String?>(null) }
    val onStart = state.screen == Screen.Start || state.screen == Screen.Create
    val selected = if (onStart) state.tabs.size else state.tabs.indexOfFirst { it.uri == state.vaultUri }.coerceAtLeast(0)
    ScrollableTabRow(
        selectedTabIndex = selected,
        edgePadding = 8.dp,
        containerColor = MaterialTheme.colorScheme.surface,
        indicator = { positions ->
            if (selected < positions.size) {
                TabRowDefaults.SecondaryIndicator(Modifier.tabIndicatorOffset(positions[selected]))
            }
        },
        divider = { HorizontalDivider() },
    ) {
        state.tabs.forEachIndexed { index, tab ->
            val active = index == selected
            Tab(
                selected = active,
                onClick = { if (active) menuFor = tab.uri else vm.selectTab(tab.uri) },
                text = {
                    Box {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(if (tab.unlocked) Icons.Default.Key else Icons.Default.Lock, null, Modifier.size(16.dp))
                            Spacer(Modifier.width(6.dp))
                            Text(tab.name, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 160.dp),
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal)
                        }
                        DropdownMenu(expanded = menuFor == tab.uri, onDismissRequest = { menuFor = null }) {
                            if (tab.unlocked) DropdownMenuItem(text = { Text(T("Deze database vergrendelen", "Lock this database")) },
                                leadingIcon = { Icon(Icons.Default.Lock, null) },
                                onClick = { menuFor = null; vm.selectTab(tab.uri); vm.lockVault() })
                            DropdownMenuItem(text = { Text(T("Tabblad sluiten", "Close tab")) },
                                leadingIcon = { Icon(Icons.Default.Close, null) },
                                onClick = { menuFor = null; vm.closeTab(tab.uri) })
                        }
                    }
                },
                selectedContentColor = MaterialTheme.colorScheme.primary,
                unselectedContentColor = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Tab(
            selected = onStart,
            onClick = vm::showStart,
            icon = { Icon(Icons.Default.Add, T("Database openen of maken", "Open or create a database")) },
            selectedContentColor = MaterialTheme.colorScheme.primary,
            unselectedContentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** Knop Vergrendelen: met meer databases open een keuze "deze" of "alle". */
@Composable
internal fun LockButton(vm: MainViewModel) {
    var menu by remember { mutableStateOf(false) }
    Box {
        androidx.compose.material3.IconButton(onClick = { if (vm.openCount() > 1) menu = true else vm.lockVault() }) {
            Icon(Icons.Default.Lock, T("Vergrendelen", "Lock"))
        }
        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
            DropdownMenuItem(text = { Text(T("Deze database vergrendelen", "Lock this database")) },
                leadingIcon = { Icon(Icons.Default.Lock, null) },
                onClick = { menu = false; vm.lockVault() })
            DropdownMenuItem(text = { Text(T("Alle databases vergrendelen", "Lock all databases")) },
                leadingIcon = { Icon(Icons.Default.LockOpen, null) },
                onClick = { menu = false; vm.lockAll() })
        }
    }
}
