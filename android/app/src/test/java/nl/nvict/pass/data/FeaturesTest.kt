package nl.nvict.pass.data

import app.keemobile.kotpass.cryptography.EncryptedValue
import app.keemobile.kotpass.database.Credentials
import app.keemobile.kotpass.database.KeePassDatabase
import app.keemobile.kotpass.database.decode
import app.keemobile.kotpass.database.encode
import app.keemobile.kotpass.database.modifiers.binaries
import app.keemobile.kotpass.database.modifiers.modifyGroup
import app.keemobile.kotpass.database.modifiers.modifyParentGroup
import app.keemobile.kotpass.models.CustomDataValue
import app.keemobile.kotpass.models.Group
import app.keemobile.kotpass.models.TimeData
import nl.nvict.pass.ui.ICONS
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.time.Instant
import java.time.LocalDate
import java.util.UUID

/** Importeren, back-up, pictogrammen, groepskleur en wachtwoordcontrole (zelfde gevallen als de Windows-tests). */
class FeaturesTest {
    private val password = "Test-Wachtwoord-2026!"

    private fun resource(name: String): ByteArray =
        javaClass.classLoader!!.getResourceAsStream(name)!!.readBytes()

    private fun credentials() = Credentials.from(EncryptedValue.fromString(password), resource("windows.keyx"))
    private fun open(bytes: ByteArray) = KeePassDatabase.decode(ByteArrayInputStream(bytes), credentials())
    private fun encode(db: KeePassDatabase): ByteArray = ByteArrayOutputStream().use { db.encode(it); it.toByteArray() }

    @Test
    fun parsesChrome() {
        val r = Transfer.parseCsv("name,url,username,password,note\nBank,https://bank.nl,jan,geheim,hoi\n")
        assertEquals("Chrome / Edge", r.source)
        assertEquals(Transfer.Record("Bank", "jan", "geheim", "https://bank.nl", "hoi"), r.records.single())
    }

    @Test
    fun parsesBitwardenWithFolderAndSkipsCards() {
        val r = Transfer.parseCsv(
            "folder,favorite,type,name,notes,fields,reprompt,login_uri,login_username,login_password,login_totp\n" +
                "Werk,1,login,Portal,,,0,https://portal.nl,jan,pw,\nWerk,,card,Kaart,,,0,,,,\n")
        assertEquals("Bitwarden", r.source)
        val p = r.records.single()
        assertEquals(listOf("Portal", "jan", "pw", "https://portal.nl", "Werk"), listOf(p.title, p.username, p.password, p.url, p.group))
        assertTrue(p.favorite)
    }

    @Test
    fun parsesKeePassXcAndQuotedFields() {
        val r = Transfer.parseCsv(
            "\"Group\",\"Title\",\"Username\",\"Password\",\"URL\",\"Notes\",\"TOTP\",\"Icon\",\"Last Modified\",\"Created\"\r\n" +
                "\"Root/Werk/Klant\",\"Mail, privé\",\"jan\",\"p\"\"w\",\"https://m.nl\",\"regel 1\nregel 2\",\"\",\"0\",\"\",\"\"\r\n")
        assertEquals("KeePassXC", r.source)
        val m = r.records.single()
        assertEquals(listOf("Mail, privé", "p\"w", "regel 1\nregel 2", "Werk/Klant"), listOf(m.title, m.password, m.notes, m.group))
    }

    @Test
    fun parsesSemicolonCsvAndRejectsUnknown() {
        val r = Transfer.parseCsv("Titel;Gebruikersnaam;Wachtwoord;Website\nRouter;admin;pw;http://192.168.1.1\n")
        assertEquals("CSV", r.source)
        assertEquals("Router", r.records.single().title)
        try {
            Transfer.parseCsv("a,b\n1,2\n")
            fail("onbekend formaat")
        } catch (_: Transfer.ImportException) {
        }
    }

    @Test
    fun exportIsReadBack() {
        val csv = Transfer.exportCsv(listOf(listOf("Root/Werk", "Mail", "jan", "p\"w,x", "https://m.nl", "a\nb", "", "0", "", "")))
        val back = Transfer.parseCsv(csv).records.single()
        assertEquals(listOf("Mail", "p\"w,x", "a\nb", "Werk"), listOf(back.title, back.password, back.notes, back.group))
    }

    @Test
    fun autoBackupKeepsTen() {
        val names = (1..12).map { AutoBackup.fileName("Wachtwoorden", LocalDate.of(2026, 1, it)) } + "iets anders.kdbx" +
            AutoBackup.fileName("Andere", LocalDate.of(2025, 1, 1))
        assertEquals(listOf("Wachtwoorden auto 2026-01-02.kdbx", "Wachtwoorden auto 2026-01-01.kdbx"),
            AutoBackup.toDelete("Wachtwoorden", names))
    }

    @Test
    fun iconsStoreAndResolve() {
        assertEquals(109, ICONS.size)
        val cart = IconStore.indexOf("shopping_cart")!!
        val (id, name) = IconStore.storage(cart)
        assertEquals(66, id)
        assertEquals(cart, IconStore.resolve(id, name))
        assertEquals(37, IconStore.resolve(37, null))
        assertEquals(37, IconStore.storage(37).first)
        assertEquals(null, IconStore.storage(37).second)
    }

    @Test
    fun groupColorTravels() {
        var pc = open(resource("windows.kdbx"))
        val werk = Group(uuid = UUID.randomUUID(), name = "Werk", times = TimeData.create(Instant.parse("2026-01-01T00:00:00Z")))
        pc = pc.modifyParentGroup { copy(groups = groups + werk) }
        val start = encode(pc)
        val phone = open(start)
        val now = Instant.now()
        pc = open(start).modifyGroup(werk.uuid) {
            copy(customData = customData + (Vault.GROUP_COLOR to CustomDataValue("#23884c", now)),
                times = times!!.copy(lastModificationTime = now))
        }
        val merged = Merge.merge(phone, open(encode(pc))).database
        assertEquals("#23884c", merged.content.group.groups.first { it.uuid == werk.uuid }.customData[Vault.GROUP_COLOR]?.value)
    }

    @Test
    fun healthFindsProblems() {
        val now = Instant.parse("2026-12-12T00:00:00Z")
        fun e(title: String, pw: String, changed: Instant? = null, expires: Instant? = null) =
            EntryItem(UUID.randomUUID(), title, "", pw, "", passwordChanged = changed, expires = expires)
        val items = listOf(
            e("a", "welkom"), e("b", "Fiets-Molen-Zeeland-47"), e("c", "Fiets-Molen-Zeeland-47"),
            e("d", "Xq9!vLm#2pRt\$8wZ", now.minusSeconds(400L * 86400)),
            e("e", "Kq7#vLm!3pRt\$9wZ", expires = now.minusSeconds(86400)),
            e("f", "Mq7#vLm!3pRt\$9wQ", expires = now.plusSeconds(5L * 86400)),
        )
        val h = Health.check(items, now)
        assertEquals(listOf("a"), h.weak.map { it.title })
        assertEquals(listOf(listOf("b", "c")), h.reused.map { g -> g.map { it.title } })
        assertEquals(listOf("d"), h.old.map { it.title })
        assertEquals(listOf("e"), h.expired.map { it.title })
        assertEquals(listOf("f"), h.expiring.map { it.title })
    }

    @Test
    fun expiryChangeIsKeptWhenEditing() {
        val start = Instant.parse("2026-01-01T00:00:00Z")
        val expired = Instant.parse("2026-12-01T23:59:00Z")
        val entry = app.keemobile.kotpass.models.Entry(uuid = UUID.randomUUID(),
            times = TimeData.create(start).copy(expiryTime = expired, expires = true))
        var db = open(resource("windows.kdbx")).modifyParentGroup { copy(entries = entries + entry) }
        val now = Instant.now()
        db = db.editEntry(entry.uuid) { copy(times = times!!.copy(expires = false, expiryTime = null, lastModificationTime = now)) }
        val saved = open(encode(db)).content.group.entries.first { it.uuid == entry.uuid }
        assertEquals(false, saved.times!!.expires)
        assertTrue(saved.times!!.lastModificationTime!! > start)
    }

    @Test
    fun cleanTags() {
        assertEquals(listOf("Werk", "bank"), Vault.cleanTags(listOf("Werk", " bank ", "werk", "")))
    }

    @Test
    fun attachmentsAddKeepRemove() {
        // Database met één item, bewaard en opnieuw geopend zoals in de app
        val entryId = UUID.randomUUID()
        var db: KeePassDatabase = KeePassDatabase.Ver4x.create("root", app.keemobile.kotpass.models.Meta(), credentials())
        val (withFile, refs) = Vault.withAttachments(db, emptyList(),
            listOf(NewAttachment("contract.pdf", "inhoud 1".toByteArray()), NewAttachment("foto.jpg", ByteArray(5000) { it.toByte() })))
        db = withFile.modifyParentGroup { copy(entries = entries + app.keemobile.kotpass.models.Entry(uuid = entryId, binaries = refs)) }
        db = open(encode(db))
        val entry = db.content.group.entries.single()
        assertEquals(listOf("contract.pdf", "foto.jpg"), entry.binaries.map { it.name })
        assertEquals("inhoud 1", String(db.binaries[entry.binaries[0].hash]!!.getContent()))
        assertEquals(5000, db.binaries[entry.binaries[1].hash]!!.getContent().size)

        // Bestaande houden (data = null), één weghalen, één nieuwe erbij
        val (next, refs2) = Vault.withAttachments(db, entry.binaries,
            listOf(NewAttachment("foto.jpg"), NewAttachment("notitie.txt", "nieuw".toByteArray())))
        db = Vault.pruneBinaries(next.modifyParentGroup {
            copy(entries = entries.map { if (it.uuid == entryId) it.copy(binaries = refs2) else it })
        })
        db = open(encode(db))
        val after = db.content.group.entries.single()
        assertEquals(listOf("foto.jpg", "notitie.txt"), after.binaries.map { it.name })
        assertEquals("nieuw", String(db.binaries[after.binaries[1].hash]!!.getContent()))
        assertEquals(2, db.binaries.size) // de inhoud van contract.pdf is uit het bestand
    }
}
