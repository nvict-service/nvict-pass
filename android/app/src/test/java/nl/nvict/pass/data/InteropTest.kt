package nl.nvict.pass.data

import app.keemobile.kotpass.constants.BasicField
import app.keemobile.kotpass.cryptography.EncryptedValue
import app.keemobile.kotpass.database.Credentials
import app.keemobile.kotpass.database.KeePassDatabase
import app.keemobile.kotpass.database.decode
import app.keemobile.kotpass.database.encode
import app.keemobile.kotpass.database.modifiers.modifyEntry
import app.keemobile.kotpass.database.modifiers.modifyParentGroup
import app.keemobile.kotpass.database.modifiers.moveEntry
import app.keemobile.kotpass.database.modifiers.moveGroup
import app.keemobile.kotpass.database.modifiers.removeEntry
import app.keemobile.kotpass.errors.CryptoError
import app.keemobile.kotpass.models.Entry
import app.keemobile.kotpass.models.EntryFields
import app.keemobile.kotpass.models.EntryValue
import app.keemobile.kotpass.models.Group
import app.keemobile.kotpass.models.TimeData
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.time.Instant
import java.util.UUID

/** Werkt een database van de Windows-versie op Android, en werkt samenvoegen? */
class InteropTest {
    private val password = "Test-Wachtwoord-2026!"

    private fun resource(name: String): ByteArray =
        javaClass.classLoader!!.getResourceAsStream(name)!!.readBytes()

    private fun credentials() = Credentials.from(EncryptedValue.fromString(password), resource("windows.keyx"))

    private fun open(bytes: ByteArray) = KeePassDatabase.decode(ByteArrayInputStream(bytes), credentials())

    private fun encode(db: KeePassDatabase): ByteArray =
        ByteArrayOutputStream().use { db.encode(it); it.toByteArray() }

    private fun titles(group: Group): List<String> {
        val out = mutableListOf<String>()
        fun walk(g: Group) {
            g.entries.forEach { out.add(it.fields.title?.content ?: "") }
            g.groups.forEach(::walk)
        }
        walk(group)
        return out.sorted()
    }

    private fun newEntry(title: String) = Entry(
        uuid = UUID.randomUUID(),
        fields = EntryFields.of(
            BasicField.Title() to EntryValue.Plain(title),
            BasicField.UserName() to EntryValue.Plain(""),
            BasicField.Password() to EntryValue.Encrypted(EncryptedValue.fromString("pw")),
            BasicField.Url() to EntryValue.Plain(""),
            BasicField.Notes() to EntryValue.Plain(""),
        ),
    )

    @Test
    fun opensWindowsDatabaseWithKeyfile() {
        val db = open(resource("windows.kdbx"))
        assertEquals(listOf("Bank", "Mail"), titles(db.content.group))
        assertTrue("verwijdering moet in DeletedObjects staan", db.content.deletedObjects.isNotEmpty())
    }

    @Test
    fun wrongPasswordIsDetected() {
        try {
            KeePassDatabase.decode(
                ByteArrayInputStream(resource("windows.kdbx")),
                Credentials.from(EncryptedValue.fromString("fout"), resource("windows.keyx")),
            )
            fail("had moeten mislukken")
        } catch (e: CryptoError.InvalidKey) {
            // goed
        }
    }

    @Test
    fun keyfileRecoveryCodeMatchesWindows() {
        val key = Keyfile.keyFromXml(resource("windows.keyx"))
        assertNotNull(key)
        assertEquals("630DCD29", Keyfile.checksum(key!!))
        val code = Keyfile.recoveryGroups(key).joinToString(" ")
        assertEquals(key.toList(), Keyfile.keyFromRecoveryCode(code.lowercase(), "630dcd29")!!.toList())
    }

    @Test
    fun twoDevicesMerge() {
        val original = resource("windows.kdbx")
        // Telefoon en pc openen dezelfde versie
        var phone = open(original)
        var pc = open(original)
        // pc: item toevoegen en Bank wijzigen; telefoon: Mail verwijderen en eigen item toevoegen
        pc = pc.modifyParentGroup { copy(entries = entries + newEntry("Van pc")) }
        val bank = pc.content.group.entries.first { it.fields.title?.content == "Bank" }.uuid
        val later = Instant.now().plusSeconds(5)
        pc = pc.modifyEntry(bank) {
            copy(
                fields = fields + (BasicField.Password() to EntryValue.Encrypted(EncryptedValue.fromString("nieuw"))),
                times = (times ?: TimeData.create()).copy(lastModificationTime = later),
            )
        }
        val pcFile = encode(pc)

        val mail = phone.content.group.entries.first { it.fields.title?.content == "Mail" }.uuid
        phone = phone.removeEntry(mail).modifyParentGroup { copy(entries = entries + newEntry("Van telefoon")) }

        // Telefoon slaat op: het bestand is intussen door de pc gewijzigd -> samenvoegen
        val result = Merge.merge(phone, open(pcFile))
        val merged = open(encode(result.database))
        assertEquals(listOf("Bank", "Van pc", "Van telefoon"), titles(merged.content.group))
        val mergedBank = merged.content.group.entries.first { it.uuid == bank }
        assertEquals("nieuw", mergedBank.fields.password?.content)
        assertTrue(result.localHasMore)

        // De pc haalt de wijziging van de telefoon op: Mail moet daar ook verdwijnen
        val back = Merge.merge(open(pcFile), merged)
        assertEquals(listOf("Bank", "Van pc", "Van telefoon"), titles(back.database.content.group))
    }

    @Test
    fun moveToGroupTravelsToOtherDevice() {
        val original = resource("windows.kdbx")
        var pc = open(original)
        val folder = Group(uuid = UUID.randomUUID(), name = "Werk")
        pc = pc.modifyParentGroup { copy(groups = groups + folder) }
        val bank = pc.content.group.entries.first { it.fields.title?.content == "Bank" }.uuid
        pc = pc.moveEntry(bank, folder.uuid)
        val pcFile = encode(pc)

        val phone = open(original)
        val result = Merge.merge(phone, open(pcFile))
        val merged = open(encode(result.database))
        val werk = merged.content.group.groups.first { it.uuid == folder.uuid }
        assertEquals(listOf("Bank"), werk.entries.map { it.fields.title?.content })
        assertTrue(merged.content.group.entries.none { it.uuid == bank })
    }

    @Test
    fun groupMovedToRecycleBinTravelsToOtherDevice() {
        var pc = open(resource("windows.kdbx"))
        // Een minuut oud: tijden zijn in hele seconden, dus maken en verplaatsen in dezelfde seconde is niet te onderscheiden
        val werk = Group(uuid = UUID.randomUUID(), name = "Werk", times = TimeData.create(Instant.now().minusSeconds(60)))
        pc = pc.modifyParentGroup { copy(groups = groups + werk) }
        val start = encode(pc)
        val phone = open(start)
        val bin = Group(uuid = UUID.randomUUID(), name = "Prullenbak")
        pc = open(start).modifyParentGroup { copy(groups = groups + bin) }.moveGroup(werk.uuid, bin.uuid)
        val merged = Merge.merge(phone, open(encode(pc))).database
        val root = merged.content.group
        assertTrue(root.groups.none { it.uuid == werk.uuid })
        assertEquals(listOf(werk.uuid), root.groups.first { it.uuid == bin.uuid }.groups.map { it.uuid })
    }

    @Test
    fun strengthAndGenerator() {
        repeat(20) {
            val pw = Generator.generate()
            assertEquals(20, pw.length)
            assertTrue(Strength.score(pw) >= Strength.MASTER_MIN)
        }
        assertTrue(Strength.score("welkom123") < Strength.MASTER_MIN)
        assertTrue(Strength.score("Fiets-Tomaat-Wolk-Haven7") >= Strength.MASTER_MIN)
    }
}
