package nl.nvict.pass.data

import android.content.Context
import android.net.Uri
import android.provider.DocumentsContract
import java.time.LocalDate

/**
 * Automatische back-up naar een zelf gekozen map (bv. op de NAS of in een cloud-app): na elke wijziging een kopie
 * van het (versleutelde) databasebestand. Eén bestand per dag ("<naam> auto jjjj-mm-dd.kdbx"; een latere wijziging
 * op dezelfde dag vervangt het), de laatste 10 blijven staan; andere bestanden in de map blijven ongemoeid.
 * Zelfde regels als `nvict_pass/core/autobackup.py`.
 */
object AutoBackup {
    const val KEEP = 10

    private fun safe(name: String) = name.replace(Regex("[^\\w\\- ]"), "_").trim().ifEmpty { "database" }

    fun fileName(databaseName: String, day: LocalDate = LocalDate.now()) = "${safe(databaseName)} auto $day.kdbx"

    /** Welke automatische back-ups van deze database weg mogen (alles behalve de nieuwste [KEEP]). */
    fun toDelete(databaseName: String, names: List<String>): List<String> {
        val pattern = Regex(Regex.escape(safe(databaseName)) + " auto \\d{4}-\\d{2}-\\d{2}\\.kdbx")
        return names.filter { pattern.matches(it) }.sortedDescending().drop(KEEP)
    }

    /** Na elk opslaan; doet niets als er geen map gekozen is. Fouten worden bewaard voor de instellingen. */
    fun afterSave(context: Context, databaseName: String, data: ByteArray) {
        val prefs = Prefs(context)
        val folder = prefs.autoBackupFolder.takeIf { it.isNotEmpty() } ?: return
        try {
            write(context, Uri.parse(folder), databaseName, data)
            prefs.autoBackupAt = System.currentTimeMillis()
            prefs.autoBackupError = ""
        } catch (e: Exception) {
            prefs.autoBackupError = e.message ?: e.javaClass.simpleName
        }
    }

    private fun write(context: Context, tree: Uri, databaseName: String, data: ByteArray) {
        val resolver = context.contentResolver
        val treeId = DocumentsContract.getTreeDocumentId(tree)
        val parent = DocumentsContract.buildDocumentUriUsingTree(tree, treeId)
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, treeId)
        val existing = mutableMapOf<String, Uri>()
        resolver.query(children, arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME),
            null, null, null)?.use { cursor ->
            while (cursor.moveToNext()) {
                val id = cursor.getString(0) ?: continue
                val name = cursor.getString(1) ?: continue
                existing[name] = DocumentsContract.buildDocumentUriUsingTree(tree, id)
            }
        }
        val name = fileName(databaseName)
        val target = existing[name]
            ?: DocumentsContract.createDocument(resolver, parent, "application/octet-stream", name)
            ?: throw StorageException(T("Kan geen bestand maken in de back-upmap.", "Cannot create a file in the backup folder."))
        var written = false
        for (mode in listOf("wt", "w")) {
            try {
                resolver.openOutputStream(target, mode)?.use { it.write(data) } ?: continue
                written = true
                break
            } catch (_: Exception) {
            }
        }
        if (!written) throw StorageException(T("Kan de back-up niet schrijven.", "Cannot write the backup."))
        for (old in toDelete(databaseName, existing.keys.toList() + name)) {
            existing[old]?.let { uri -> try { DocumentsContract.deleteDocument(resolver, uri) } catch (_: Exception) { } }
        }
    }
}
