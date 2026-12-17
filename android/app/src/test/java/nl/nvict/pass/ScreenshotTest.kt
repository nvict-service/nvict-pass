package nl.nvict.pass

import android.app.Application
import android.graphics.Bitmap
import android.net.Uri
import android.graphics.Canvas
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.keemobile.kotpass.constants.BasicField
import app.keemobile.kotpass.cryptography.EncryptedValue
import app.keemobile.kotpass.database.Credentials
import app.keemobile.kotpass.database.KeePassDatabase
import app.keemobile.kotpass.database.encode
import app.keemobile.kotpass.database.modifiers.modifyParentGroup
import app.keemobile.kotpass.models.CustomDataValue
import app.keemobile.kotpass.models.Entry
import app.keemobile.kotpass.models.EntryFields
import app.keemobile.kotpass.models.EntryValue
import app.keemobile.kotpass.models.Group
import app.keemobile.kotpass.models.Meta
import app.keemobile.kotpass.models.TimeData
import nl.nvict.pass.data.Look
import nl.nvict.pass.data.Prefs
import nl.nvict.pass.data.Secret
import nl.nvict.pass.data.Session
import nl.nvict.pass.data.Vault
import nl.nvict.pass.ui.App
import nl.nvict.pass.ui.MainViewModel
import nl.nvict.pass.ui.NVictTheme
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.io.FileOutputStream
import java.time.Instant
import java.util.Locale
import java.util.UUID

/**
 * Schermafbeeldingen voor Google Play en de website: de echte schermen van de app, gevuld met twee testdatabases
 * (verzonnen diensten en accounts, nooit echte gegevens), getekend zonder telefoon. 1080x1920 (9:16, eis van Google).
 * Draait alleen als er een map is opgegeven:
 *   gradlew :app:testDebugUnitTest --tests '*ScreenshotTest*' -PshotDir=<map> -PshotLang=nl
 */
@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w432dp-h768dp-400dpi")
class ScreenshotTest {

    @get:Rule
    val rule = createAndroidComposeRule<ComponentActivity>()

    private val target = System.getProperty("nvict.shotDir").orEmpty()
    private val dutch = System.getProperty("nvict.shotLang", "nl") == "nl"
    private val app: Application get() = ApplicationProvider.getApplicationContext()
    private lateinit var out: File
    private lateinit var vm: MainViewModel
    private lateinit var privateUri: String

    private fun t(nl: String, en: String) = if (dutch) nl else en

    @Before
    fun prepare() {
        assumeTrue(target.isNotEmpty())
        Locale.setDefault(if (dutch) Locale.forLanguageTag("nl-NL") else Locale.US)
        out = File(target, if (dutch) "nl" else "en").apply { mkdirs() }
        Session.close(app)

        val work = database(t("Zakelijk", "Business"), workGroups())
        val home = database(t("Privé", "Personal"), homeGroups(), rootEntries())
        privateUri = home.toString()
        Session.open(app, Vault.open(app, work, Secret(PASSWORD, null)))
        Session.open(app, Vault.open(app, home, Secret(PASSWORD, null)))

        val prefs = Prefs(app)
        prefs.autofillOffered = true
        prefs.openTabs = listOf(home.toString(), work.toString())
        prefs.activeTab = home.toString()
        vm = MainViewModel(app)
    }

    // ------------------------------------------------------------- testdatabases

    private class G(val name: String, val color: String, val entries: List<E>)
    private class E(val title: String, val user: String, val url: String, val favorite: Boolean = false,
                    val notes: String = "", val tags: List<String> = emptyList(), val fields: List<Pair<String, String>> = emptyList())

    private fun homeGroups() = listOf(
        G(t("Bankzaken", "Banking"), "#23884c", listOf(
            E(t("Bank", "Bank"), "jan.jansen", t("https://www.voorbeeldbank.nl", "https://www.examplebank.com"), favorite = true,
                notes = t("Inloggen met de app, dit is de reserve.", "Log in with the app, this is the fallback."),
                tags = listOf(t("Financieel", "Finance")), fields = listOf(t("Klantnummer", "Customer number") to "40 1234 567")),
            E(t("Spaarrekening", "Savings account"), "jan.jansen", t("https://sparen.voorbeeldbank.nl", "https://savings.examplebank.com")),
        )),
        G(t("E-mail", "E-mail"), "#10a2dd", listOf(
            E(t("Mijn mailbox", "My mailbox"), t("jan@voorbeeld.nl", "john@example.com"), t("https://mail.voorbeeld.nl", "https://mail.example.com"), favorite = true),
            E(t("Reserve-mailbox", "Backup mailbox"), t("jan.reserve@voorbeeld.nl", "john.backup@example.com"), t("https://webmail.voorbeeld.nl", "https://webmail.example.com")),
        )),
        G(t("Familie", "Family"), "#d2690a", listOf(
            E(t("Fotoalbum", "Photo album"), t("familie@voorbeeld.nl", "family@example.com"), t("https://fotos.voorbeeld.nl", "https://photos.example.com")),
            E("Streaming", t("familie@voorbeeld.nl", "family@example.com"), t("https://kijken.voorbeeld.nl", "https://watch.example.com")),
        )),
        G(t("Winkels", "Shopping"), "#c2185b", listOf(
            E(t("Webwinkel", "Web shop"), t("jan@voorbeeld.nl", "john@example.com"), t("https://www.voorbeeldwinkel.nl", "https://www.exampleshop.com")),
            E(t("Boekenwinkel", "Book shop"), t("jan@voorbeeld.nl", "john@example.com"), t("https://boeken.voorbeeld.nl", "https://books.example.com")),
        )),
    )

    private fun rootEntries() = listOf(
        E(t("Cloudopslag", "Cloud storage"), t("jan@voorbeeld.nl", "john@example.com"), t("https://cloud.voorbeeld.nl", "https://cloud.example.com"), favorite = true),
        E(t("Energie", "Energy"), t("jan@voorbeeld.nl", "john@example.com"), t("https://mijn.voorbeeldenergie.nl", "https://my.exampleenergy.com")),
        E(t("Thuisnetwerk", "Home network"), "admin", "http://192.168.1.1"),
        E(t("Zorgverzekering", "Health insurance"), t("jan@voorbeeld.nl", "john@example.com"), t("https://mijn.voorbeeldzorg.nl", "https://my.examplehealth.com")),
    )

    private fun workGroups() = listOf(
        G(t("Kantoor", "Office"), "#8559a5", listOf(
            E(t("Werkaccount", "Work account"), t("j.jansen@voorbeeldbedrijf.nl", "j.smith@example-company.com"), t("https://portal.voorbeeldbedrijf.nl", "https://portal.example-company.com"), favorite = true),
            E(t("Boekhouding", "Accounting"), t("j.jansen@voorbeeldbedrijf.nl", "j.smith@example-company.com"), t("https://boekhouding.voorbeeld.nl", "https://accounting.example.com")),
        )),
    )

    private fun entry(e: E): Entry {
        val now = Instant.now()
        val pairs = mutableListOf<Pair<String, EntryValue>>(
            BasicField.Title() to EntryValue.Plain(e.title),
            BasicField.UserName() to EntryValue.Plain(e.user),
            BasicField.Password() to EntryValue.Encrypted(EncryptedValue.fromString(passwordFor(e.title))),
            BasicField.Url() to EntryValue.Plain(e.url),
            BasicField.Notes() to EntryValue.Plain(e.notes),
        )
        e.fields.forEach { (name, value) -> pairs += name to EntryValue.Plain(value) }
        return Entry(
            uuid = UUID.randomUUID(), fields = EntryFields.of(*pairs.toTypedArray()), tags = e.tags,
            times = TimeData.create(now),
            customData = if (e.favorite) mapOf(Vault.FAVORITE to CustomDataValue("1", now)) else emptyMap(),
        )
    }

    /** Schrijft een database (zelfde wachtwoord voor allebei) en geeft het adres. */
    private fun database(name: String, groups: List<G>, loose: List<E> = emptyList()): Uri {
        val now = Instant.now()
        var db: KeePassDatabase = KeePassDatabase.Ver4x.create(
            rootName = name,
            meta = Meta(generator = "NVict Pass", name = name, recycleBinEnabled = false),
            credentials = Credentials.from(EncryptedValue.fromString(PASSWORD)),
        )
        val children = groups.map { g ->
            Group(uuid = UUID.randomUUID(), name = g.name, entries = g.entries.map(::entry),
                customData = mapOf(Vault.GROUP_COLOR to CustomDataValue(g.color, now)))
        }
        db = db.modifyParentGroup { copy(groups = children, entries = loose.map(::entry)) }
        val file = File(app.filesDir, "$name.kdbx")
        FileOutputStream(file).use { db.encode(it) }
        return Uri.fromFile(file)
    }

    // ------------------------------------------------------------- opnames

    private fun shot(name: String, theme: String, prepare: MainViewModel.() -> Unit) {
        Look.update { copy(theme = theme, accent = "blue", textSize = "normal", density = "normal") }
        rule.runOnUiThread { vm.prepare() }
        rule.setContent { NVictTheme { App(vm, onCopy = { _, _ -> 30 }) } }
        rule.waitForIdle()
        // Zelf tekenen: het venster van Robolectric levert geen schermopname (captureToImage wacht vergeefs)
        rule.runOnUiThread {
            val view = rule.activity.window.decorView
            val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
            view.draw(Canvas(bitmap))
            FileOutputStream(File(out, name)).use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }

    private fun entryNamed(title: String): UUID =
        Session.get(privateUri)!!.entries().first { it.title == title }.uuid

    private fun groupNamed(name: String): UUID =
        Session.get(privateUri)!!.groups().first { it.name == name }.uuid

    @Test
    fun listLight() = shot("1-lijst-licht.png", "light") { selectTab(privateUri) }

    @Test
    fun groupDark() = shot("2-groep-donker.png", "dark") {
        selectTab(privateUri)
        openGroup(groupNamed(t("Bankzaken", "Banking")))
    }

    @Test
    fun detail() = shot("3-item.png", "light") {
        selectTab(privateUri)
        showDetail(entryNamed(t("Bank", "Bank")))
    }

    @Test
    fun edit() = shot("4-bewerken.png", "dark") {
        selectTab(privateUri)
        showEdit(entryNamed(t("Mijn mailbox", "My mailbox")))
    }

    @Test
    fun settings() = shot("5-instellingen.png", "light") {
        selectTab(privateUri)
        showSettings()
    }

    private companion object {
        const val PASSWORD = "Voorbeeld-Wachtwoord-2026!"

        /** Vaste, verzonnen wachtwoorden (alleen voor deze afbeeldingen). */
        fun passwordFor(title: String): String {
            val chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!#%&*+-=?"
            var seed = title.hashCode().toLong() and 0xffffffffL
            return buildString {
                repeat(18) {
                    seed = (seed * 6364136223846793005L + 1442695040888963407L)
                    append(chars[((seed ushr 33) % chars.length).toInt().let { if (it < 0) -it else it }])
                }
            }
        }
    }
}
