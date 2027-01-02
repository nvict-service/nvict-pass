package nl.nvict.pass.data

import android.app.Application
import android.net.Uri
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import java.io.File

/** Samenvoegen met een ander databasebestand, zoals op Windows (tests/test_merge_file.py). */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [34])
class MergeFileTest {
    private val app: Application get() = ApplicationProvider.getApplicationContext()
    private val secret = Secret("Test-Wachtwoord-2026!", null)

    private fun file(name: String) = File(app.filesDir, name)
    private fun titles(vault: Vault) = vault.entries().map { it.title }.sorted()

    @Test
    fun previewChangesNothingThenMerge() {
        val main = file("KP.kdbx")
        val copy = file("KP_SM-X000_Jan-02-1136-2027_1.kdbx")
        val pc = Vault.create(app, Uri.fromFile(main), "KP", secret)
        val bank = pc.add(null, "Bank", "jan", "oud", "")
        pc.add(null, "Oud item", "", "", "")
        main.copyTo(copy, overwrite = true)
        Thread.sleep(1100) // tijden in het bestand zijn in hele seconden
        val phone = Vault.open(app, Uri.fromFile(copy), secret)
        val group = phone.addGroup(null, "Werk")
        phone.add(group, "Van telefoon", "", "", "")
        phone.update(bank, "Bank", "jan", "nieuw", "", "", emptyList(), null)
        phone.delete(phone.entries().first { it.title == "Oud item" }.uuid)
        pc.add(null, "Van pc", "", "", "")

        val before = main.readBytes()
        val beforeCopy = copy.readBytes()
        val preview = pc.previewMerge(Uri.fromFile(copy))
        assertEquals(listOf("Van telefoon"), preview.added)
        assertEquals(listOf("Bank"), preview.changed)
        assertEquals(listOf("Oud item"), preview.removed)
        assertEquals(listOf("Werk"), preview.groups)
        assertTrue(preview.sameDatabase)
        assertArrayEquals(before, main.readBytes())
        assertEquals(listOf("Bank", "Oud item", "Van pc"), titles(pc))

        pc.merge(preview)
        for (vault in listOf(pc, Vault.open(app, Uri.fromFile(main), secret))) {
            assertEquals(listOf("Bank", "Van pc", "Van telefoon"), titles(vault))
            assertEquals("nieuw", vault.get(bank)?.password)
            assertTrue(vault.history(bank).any { it.password == "oud" })
        }
        assertArrayEquals(beforeCopy, copy.readBytes())
        assertTrue(pc.previewMerge(Uri.fromFile(copy)).isEmpty)
    }

    @Test
    fun otherDatabaseWithOtherPassword() {
        val pc = Vault.create(app, Uri.fromFile(file("A.kdbx")), "A", secret)
        pc.add(null, "Eigen item", "", "", "")
        val otherSecret = Secret("Ander-Wachtwoord-2027!", null)
        val otherUri = Uri.fromFile(file("B.kdbx"))
        Vault.create(app, otherUri, "B", otherSecret).add(null, "Los item", "", "", "")
        try {
            pc.previewMerge(otherUri)
            fail("had om een ander wachtwoord moeten vragen")
        } catch (e: WrongKeyException) {
            // goed
        }
        val preview = pc.previewMerge(otherUri, otherSecret)
        assertEquals(listOf("Los item"), preview.added)
        assertFalse(preview.sameDatabase)
        pc.merge(preview)
        // het eigen hoofdwachtwoord blijft
        assertEquals(listOf("Eigen item", "Los item"), titles(Vault.open(app, Uri.fromFile(file("A.kdbx")), secret)))
    }
}
