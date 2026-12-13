package nl.nvict.pass.ui

import android.app.Activity
import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.Density
import androidx.core.view.WindowCompat
import nl.nvict.pass.data.Appearance
import nl.nvict.pass.data.Look
import nl.nvict.pass.data.T

/** NVict-huisstijl, gelijk aan NVict Reader: accent #10A2DD, paars #8559A5. */
object NVictColors {
    val Accent = Color(0xFF10A2DD)
    val AccentDark = Color(0xFF0B86B8)
    val Purple = Color(0xFF8559A5)
    val Success = Color(0xFF28A745)
    val Warning = Color(0xFFFF8C00)
    val Error = Color(0xFFD13438)
}

/** Een accentkleur: [light] op een lichte achtergrond, [dark] op een donkere (wat lichter, voor genoeg contrast). */
class AccentColor(val key: String, val nl: String, val en: String, val light: Color, val dark: Color) {
    val label: String get() = T(nl, en)
}

/** Dezelfde kleuren als op Windows. */
val ACCENTS = listOf(
    AccentColor("blue", "Blauw", "Blue", Color(0xFF10A2DD), Color(0xFF10A2DD)),
    AccentColor("indigo", "Indigo", "Indigo", Color(0xFF4755C9), Color(0xFF8490F2)),
    AccentColor("purple", "Paars", "Purple", Color(0xFF8559A5), Color(0xFFA77FC6)),
    AccentColor("pink", "Roze", "Pink", Color(0xFFC2407E), Color(0xFFF277AD)),
    AccentColor("red", "Rood", "Red", Color(0xFFD13438), Color(0xFFFF6B6E)),
    AccentColor("orange", "Oranje", "Orange", Color(0xFFD2690A), Color(0xFFF28C28)),
    AccentColor("yellow", "Geel", "Yellow", Color(0xFFA67800), Color(0xFFF2C230)),
    AccentColor("green", "Groen", "Green", Color(0xFF23884C), Color(0xFF3CBF72)),
    AccentColor("teal", "Zeegroen", "Teal", Color(0xFF0F8A80), Color(0xFF2CC4B6)),
    AccentColor("brown", "Bruin", "Brown", Color(0xFF8A5A3C), Color(0xFFC08F6E)),
    AccentColor("graphite", "Grafiet", "Graphite", Color(0xFF5F6B7A), Color(0xFF9AA6B4)),
    AccentColor("mono", "Zwart-wit", "Black and white", Color(0xFF2B2B2B), Color(0xFFE6E6E6)),
)

/** "Kleuren van je achtergrond" (Material You) kan pas vanaf Android 12. */
val dynamicColorAvailable: Boolean get() = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S

/** De gekozen weergave, voor de lijst en de pictogrammen. */
val LocalAppearance = staticCompositionLocalOf { Appearance() }

private fun lightScheme(accent: AccentColor): ColorScheme {
    val secondary = if (accent.key == "purple") NVictColors.Accent else NVictColors.Purple
    return lightColorScheme(
        primary = accent.light,
        onPrimary = Color.White,
        primaryContainer = lerp(accent.light, Color.White, 0.82f),
        onPrimaryContainer = lerp(accent.light, Color.Black, 0.65f),
        secondary = secondary,
        onSecondary = Color.White,
        secondaryContainer = lerp(secondary, Color.White, 0.82f),
        onSecondaryContainer = lerp(secondary, Color.Black, 0.65f),
        background = Color(0xFFF3F3F3),
        onBackground = Color(0xFF1C1C1C),
        surface = Color(0xFFF3F3F3),
        onSurface = Color(0xFF1C1C1C),
        surfaceVariant = Color(0xFFE6E6E6),
        onSurfaceVariant = Color(0xFF737373),
        surfaceContainer = Color(0xFFFFFFFF),
        surfaceContainerHigh = Color(0xFFEDEDED),
        surfaceContainerHighest = Color(0xFFE4E4E4),
        outline = Color(0xFFB0B0B0),
        outlineVariant = Color(0xFFDADADA),
        error = NVictColors.Error,
        onError = Color.White,
    )
}

private fun darkScheme(accent: AccentColor): ColorScheme {
    val secondary = if (accent.key == "purple") NVictColors.Accent else Color(0xFFA77FC6)
    return darkColorScheme(
        primary = accent.dark,
        onPrimary = if (accent.key == "graphite" || accent.dark.luminance() > 0.40f) Color(0xFF14181D) else Color.White,
        primaryContainer = lerp(accent.dark, Color.Black, 0.45f),
        onPrimaryContainer = Color.White,
        secondary = secondary,
        onSecondary = Color.White,
        secondaryContainer = lerp(secondary, Color.Black, 0.55f),
        onSecondaryContainer = lerp(secondary, Color.White, 0.75f),
        background = Color(0xFF1E1E1E),
        onBackground = Color(0xFFF0F0F0),
        surface = Color(0xFF1E1E1E),
        onSurface = Color(0xFFF0F0F0),
        surfaceVariant = Color(0xFF3A3A3A),
        onSurfaceVariant = Color(0xFFA0A0A0),
        surfaceContainer = Color(0xFF2D2D2D),
        surfaceContainerHigh = Color(0xFF363636),
        surfaceContainerHighest = Color(0xFF404040),
        outline = Color(0xFF777777),
        outlineVariant = Color(0xFF3F3F3F),
        error = Color(0xFFFF6B6E),
        onError = Color.White,
    )
}

/** Echt zwart: de achtergrond helemaal zwart, kaarten net iets lichter. */
private fun ColorScheme.black(): ColorScheme = copy(
    background = Color.Black,
    surface = Color.Black,
    surfaceVariant = Color(0xFF262626),
    surfaceContainerLowest = Color.Black,
    surfaceContainerLow = Color(0xFF0A0A0A),
    surfaceContainer = Color(0xFF121212),
    surfaceContainerHigh = Color(0xFF1A1A1A),
    surfaceContainerHighest = Color(0xFF222222),
    outlineVariant = Color(0xFF2A2A2A),
)

/** Schermafbeeldingen blokkeren of toestaan volgens de instelling; volgt wijzigingen meteen. */
fun androidx.activity.ComponentActivity.followScreenCapture() {
    fun apply(allow: Boolean) {
        if (allow) window.clearFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
        else window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
    }
    apply(Look.state.value.allowScreenshots)
    lifecycleScope.launch { Look.state.collect { apply(it.allowScreenshots) } }
}

/** Scherm aan houden zolang dit onderdeel zichtbaar is (bij een getoond wachtwoord, als dat aan staat). */
@Composable
fun KeepScreenOnWhileShown() {
    if (!LocalAppearance.current.keepScreenOn) return
    val view = LocalView.current
    DisposableEffect(view) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }
}

@Composable
fun NVictTheme(content: @Composable () -> Unit) {
    val look by Look.state.collectAsState()
    val isDark = when (look.theme) {
        "light" -> false
        "dark", "black" -> true
        else -> isSystemInDarkTheme()
    }
    val context = LocalContext.current
    val accent = ACCENTS.firstOrNull { it.key == look.accent } ?: ACCENTS.first()
    val base = if (look.accent == "dynamic" && dynamicColorAvailable) {
        if (isDark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
    } else {
        if (isDark) darkScheme(accent) else lightScheme(accent)
    }
    val scheme = if (isDark && look.theme == "black") base.black() else base

    val view = LocalView.current
    if (!view.isInEditMode) {
        SideEffect {
            val window = (view.context as? Activity)?.window ?: return@SideEffect
            WindowCompat.getInsetsController(window, view).apply {
                isAppearanceLightStatusBars = !isDark
                isAppearanceLightNavigationBars = !isDark
            }
        }
    }
    val density = LocalDensity.current
    CompositionLocalProvider(
        LocalAppearance provides look,
        LocalDensity provides Density(density.density, density.fontScale * look.fontScale),
    ) {
        MaterialTheme(colorScheme = scheme, content = content)
    }
}
