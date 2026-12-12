package nl.nvict.pass.ui

import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import nl.nvict.pass.data.EntryItem
import nl.nvict.pass.data.GroupItem
import nl.nvict.pass.data.IconStore
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.T
import nl.nvict.pass.data.Vault
import java.util.UUID

private val vectors = HashMap<Int, ImageVector>()

/** Een ingebouwd pictogram (zie [ICONS]) als vector; één keer opgebouwd. */
internal fun iconVector(index: Int): ImageVector = synchronized(vectors) {
    val i = if (index in ICONS.indices) index else 0
    vectors.getOrPut(i) {
        val builder = ImageVector.Builder(name = ICONS[i].name, defaultWidth = 24.dp, defaultHeight = 24.dp,
            viewportWidth = 24f, viewportHeight = 24f)
        // elk pad apart (gescheiden door "|"), zoals in het oorspronkelijke SVG-bestand
        ICONS[i].path.split('|').forEach { part -> builder.addPath(pathData = addPathNodes(part), fill = SolidColor(Color.Black)) }
        builder.build()
    }
}

/** Eigen pictogrammen uit de database, één keer omgezet; weg zodra de database dicht gaat. */
private object IconImages {
    private var owner: Vault? = null
    private val cache = HashMap<UUID, ImageBitmap?>()

    @Synchronized
    fun get(uuid: UUID): ImageBitmap? {
        val vault = Session.vault
        if (vault !== owner) {
            cache.clear()
            owner = vault
        }
        if (vault == null) return null
        return cache.getOrPut(uuid) {
            try {
                vault.customIcon(uuid)?.let { BitmapFactory.decodeByteArray(it, 0, it.size)?.asImageBitmap() }
            } catch (_: Exception) {
                null
            }
        }
    }
}

/** Pictogram van een item volgens de gekozen weergave: gekleurd rondje met letter of een eenvoudig pictogram. */
@Composable
internal fun EntryIcon(item: EntryItem, size: Int = 42) {
    if (LocalAppearance.current.icons == "keepass") {
        KeePassIcon(item.icon, item.customIcon, size)
    } else {
        Avatar(item.title, size)
    }
}

/** Pictogram van een groep in de pictogramweergave; null = de gewone map tonen. */
@Composable
internal fun groupIconOrNull(group: GroupItem, size: Int = 40): (@Composable () -> Unit)? {
    if (LocalAppearance.current.icons != "keepass") return null
    if (group.customIcon == null && group.icon == IconStore.FOLDER) return null
    return { KeePassIcon(group.icon, group.customIcon, size) }
}

@Composable
internal fun KeePassIcon(icon: Int, custom: UUID?, size: Int) {
    val image = custom?.let { IconImages.get(it) }
    Box(
        Modifier.size(size.dp).clip(RoundedCornerShape((size * 0.26).dp))
            .background(MaterialTheme.colorScheme.primaryContainer),
        contentAlignment = Alignment.Center,
    ) {
        if (image != null) {
            Image(image, null, Modifier.size((size * 0.72).dp), contentScale = ContentScale.Fit)
        } else {
            Icon(iconVector(icon), null, Modifier.size((size * 0.6).dp), tint = MaterialTheme.colorScheme.primary)
        }
    }
}

/** Kiezen uit de ingebouwde pictogrammen (eerst de veelgebruikte). */
@Composable
internal fun IconPickerDialog(current: Int, onPick: (Int) -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(T("Pictogram kiezen", "Choose icon")) },
        text = {
            LazyVerticalGrid(
                columns = GridCells.Adaptive(52.dp),
                modifier = Modifier.fillMaxWidth().heightIn(max = 420.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                items(IconStore.pickerOrder) { index ->
                    val selected = index == current
                    Box(
                        Modifier.aspectRatio(1f).clip(RoundedCornerShape(12.dp))
                            .background(if (selected) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerHigh)
                            .then(if (selected) Modifier.border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(12.dp)) else Modifier)
                            .clickable { onPick(index) }
                            .padding(4.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(iconVector(index), null, Modifier.size(26.dp), tint = MaterialTheme.colorScheme.primary)
                    }
                }
            }
        },
        confirmButton = {},
        dismissButton = { TextButton(onClick = onDismiss) { Text(T("Annuleren", "Cancel")) } },
    )
}
