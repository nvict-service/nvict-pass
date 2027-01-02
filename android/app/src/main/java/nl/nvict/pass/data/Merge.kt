package nl.nvict.pass.data

import app.keemobile.kotpass.database.KeePassDatabase
import app.keemobile.kotpass.database.modifiers.binaries
import app.keemobile.kotpass.database.modifiers.modifyBinaries
import app.keemobile.kotpass.database.modifiers.modifyContent
import app.keemobile.kotpass.database.modifiers.modifyMeta
import app.keemobile.kotpass.models.DeletedObject
import app.keemobile.kotpass.models.Entry
import app.keemobile.kotpass.models.Group
import java.time.Instant
import java.util.UUID

/**
 * Twee versies van dezelfde database samenvoegen, op dezelfde manier als de Windows-versie
 * (en KeePass/KeePassXC):
 * - items worden herkend aan hun UUID;
 * - de laatst gewijzigde versie wint, de andere gaat naar de geschiedenis;
 * - verwijderingen reizen mee via DeletedObjects.
 */
object Merge {

    data class Result(
        val database: KeePassDatabase,
        val added: Int,
        val updated: Int,
        val removed: Int,
        /** De lokale versie heeft iets wat de andere nog niet heeft: opslaan nodig. */
        val localHasMore: Boolean,
    ) {
        val changed get() = added + updated + removed > 0
    }

    private val EPOCH: Instant = Instant.EPOCH.minusSeconds(62_135_596_800L) // 0001-01-01

    private fun Entry.modified(): Instant = times?.lastModificationTime ?: EPOCH
    private fun Group.modified(): Instant = times?.lastModificationTime ?: EPOCH
    private fun Entry.moved(): Instant = times?.locationChanged ?: EPOCH
    private fun Group.moved(): Instant = times?.locationChanged ?: EPOCH

    /** Is `candidate` dezelfde groep als `group` of een subgroep ervan? (dan zou verplaatsen een kring maken) */
    private fun isDescendant(candidate: UUID, group: UUID, parents: Map<UUID, UUID?>): Boolean {
        var cursor: UUID? = candidate
        while (cursor != null) {
            if (cursor == group) return true
            cursor = parents[cursor]
        }
        return false
    }

    private fun Group.allEntries(): Map<UUID, Pair<UUID, Entry>> {
        val out = LinkedHashMap<UUID, Pair<UUID, Entry>>()
        fun walk(g: Group) {
            g.entries.forEach { out[it.uuid] = g.uuid to it }
            g.groups.forEach(::walk)
        }
        walk(this)
        return out
    }

    private fun Group.allGroups(): Map<UUID, Pair<UUID?, Group>> {
        val out = LinkedHashMap<UUID, Pair<UUID?, Group>>()
        fun walk(g: Group, parent: UUID?) {
            out[g.uuid] = parent to g
            g.groups.forEach { walk(it, g.uuid) }
        }
        walk(this, null)
        return out
    }

    private fun sameVersion(a: Entry, b: Entry): Boolean =
        a.modified() == b.modified() &&
            a.fields.entries.associate { it.key to it.value.content } ==
            b.fields.entries.associate { it.key to it.value.content }

    private fun withArchived(entry: Entry, archived: Entry): Entry {
        val plain = archived.copy(history = listOf())
        if (entry.history.any { sameVersion(it, plain) }) return entry
        return entry.copy(history = entry.history + plain)
    }

    /**
     * Zijn dit twee versies van dezelfde database? Ze hebben dan items of groepen gemeen (ook verwijderde). De hoofdgroep
     * zegt niets: die is gelijk bij alle databases die NVict Pass voor Windows heeft gemaakt.
     */
    fun related(local: KeePassDatabase, remote: KeePassDatabase): Boolean {
        fun ids(db: KeePassDatabase): Set<UUID> = db.content.group.allEntries().keys + db.content.group.allGroups().keys +
            db.content.deletedObjects.map { it.id } - db.content.group.uuid
        val theirs = ids(remote)
        return theirs.isEmpty() || ids(local).any { it in theirs }
    }

    fun merge(local: KeePassDatabase, remote: KeePassDatabase): Result {
        val deleted = HashMap<UUID, Instant>()
        for (obj in local.content.deletedObjects + remote.content.deletedObjects) {
            val known = deleted[obj.id]
            if (known == null || obj.deletionTime > known) deleted[obj.id] = obj.deletionTime
        }
        val remoteDeleted = remote.content.deletedObjects.map { it.id }.toSet()

        val localRoot = local.content.group
        val remoteRoot = remote.content.group
        val localEntries = localRoot.allEntries()
        val remoteEntries = remoteRoot.allEntries()
        val localGroups = localRoot.allGroups()
        val remoteGroups = remoteRoot.allGroups()

        var added = 0
        var updated = 0
        var removed = 0
        var localHasMore = false

        // Gewenste eindtoestand per groep: welke subgroepen en items
        val groupData = LinkedHashMap<UUID, Group>()        // groep zonder kinderen
        val groupParent = HashMap<UUID, UUID?>()
        val entriesIn = LinkedHashMap<UUID, MutableList<Entry>>()
        val childGroups = LinkedHashMap<UUID, MutableList<UUID>>()

        fun mapParent(parent: UUID?): UUID? =
            if (parent == null) null
            else if (parent == remoteRoot.uuid) localRoot.uuid
            else parent

        // Lokale structuur als basis
        for ((uuid, pair) in localGroups) {
            groupData[uuid] = pair.second.copy(groups = listOf(), entries = listOf())
            groupParent[uuid] = pair.first
            entriesIn.getOrPut(uuid) { mutableListOf() }
            pair.first?.let { childGroups.getOrPut(it) { mutableListOf() }.add(uuid) }
        }

        // 1. Groepen van de andere kant
        for ((uuid, pair) in remoteGroups) {
            if (uuid == remoteRoot.uuid) continue
            val remoteGroup = pair.second
            val existing = groupData[uuid]
            if (existing != null) {
                if (remoteGroup.modified() > existing.modified()) {
                    groupData[uuid] = existing.copy(
                        name = remoteGroup.name, notes = remoteGroup.notes,
                        icon = remoteGroup.icon, customIconUuid = remoteGroup.customIconUuid, times = remoteGroup.times, customData = remoteGroup.customData,
                    )
                }
                // Groep verplaatst (bv. naar de prullenbak): de laatste verplaatsing wint
                val newParent = mapParent(pair.first)
                val oldParent = groupParent[uuid]
                if (newParent != null && newParent != oldParent && groupData.containsKey(newParent) &&
                    !isDescendant(newParent, uuid, groupParent)
                ) {
                    if (remoteGroup.moved() > existing.moved()) {
                        oldParent?.let { childGroups[it]?.remove(uuid) }
                        childGroups.getOrPut(newParent) { mutableListOf() }.add(uuid)
                        groupParent[uuid] = newParent
                        groupData[uuid] = groupData.getValue(uuid).copy(times = remoteGroup.times)
                        updated++
                    } else {
                        localHasMore = true
                    }
                }
                continue
            }
            val del = deleted[uuid]
            if (del != null && del >= remoteGroup.modified()) continue
            var parent = mapParent(pair.first)
            if (parent == null || !groupData.containsKey(parent)) parent = localRoot.uuid
            groupData[uuid] = remoteGroup.copy(groups = listOf(), entries = listOf())
            groupParent[uuid] = parent
            entriesIn.getOrPut(uuid) { mutableListOf() }
            childGroups.getOrPut(parent) { mutableListOf() }.add(uuid)
            deleted.remove(uuid)
        }

        // 2. Items
        val finalEntries = LinkedHashMap<UUID, Pair<UUID, Entry>>()
        for ((uuid, pair) in localEntries) finalEntries[uuid] = pair
        for ((uuid, pair) in remoteEntries) {
            val remoteEntry = pair.second
            val localPair = localEntries[uuid]
            if (localPair == null) {
                val del = deleted[uuid]
                if (del != null && del >= remoteEntry.modified()) continue
                var parent = mapParent(pair.first) ?: localRoot.uuid
                if (!groupData.containsKey(parent)) parent = localRoot.uuid
                finalEntries[uuid] = parent to remoteEntry
                deleted.remove(uuid)
                added++
                continue
            }
            val localEntry = localPair.second
            // Verplaatst naar een andere groep: de laatste verplaatsing wint (locationChanged, zoals KeePass)
            var parent = localPair.first
            val remoteParent = mapParent(pair.first)
            if (remoteParent != null && remoteParent != parent) {
                if (remoteEntry.moved() > localEntry.moved() && groupData.containsKey(remoteParent)) {
                    parent = remoteParent
                    finalEntries[uuid] = parent to localEntry
                    updated++
                } else {
                    localHasMore = true
                }
            }
            when {
                remoteEntry.modified() > localEntry.modified() -> {
                    finalEntries[uuid] = parent to withArchived(remoteEntry, localEntry)
                    updated++
                }
                localEntry.modified() > remoteEntry.modified() -> {
                    finalEntries[uuid] = parent to withArchived(localEntry, remoteEntry)
                    localHasMore = true
                }
            }
        }

        // 3. Verwijderingen toepassen
        for ((uuid, pair) in localEntries) {
            if (remoteEntries.containsKey(uuid)) continue
            val del = deleted[uuid]
            if (del != null && del >= pair.second.modified()) {
                finalEntries.remove(uuid)
                removed++
            } else {
                deleted.remove(uuid)
                localHasMore = true
            }
        }
        for ((uuid, pair) in finalEntries) entriesIn.getOrPut(pair.first) { mutableListOf() }.add(pair.second)

        // Lege groepen die elders zijn verwijderd
        fun isEmpty(uuid: UUID): Boolean =
            entriesIn[uuid].isNullOrEmpty() && childGroups[uuid].orEmpty().all { isEmpty(it) && shouldDrop(it, deleted, groupData) }
        val dropped = groupData.keys.filter { it != localRoot.uuid && shouldDrop(it, deleted, groupData) && isEmpty(it) }.toSet()
        removed += dropped.size

        fun build(uuid: UUID): Group {
            val base = groupData.getValue(uuid)
            return base.copy(
                entries = entriesIn[uuid].orEmpty().toList(),
                groups = childGroups[uuid].orEmpty().filter { it !in dropped }.map(::build),
            )
        }
        val newRoot = build(localRoot.uuid)

        if (deleted.keys.any { it !in remoteDeleted }) localHasMore = true
        val existing = finalEntries.keys + groupData.keys.filter { it !in dropped }
        val newDeleted = deleted.filterKeys { it !in existing }
            .map { DeletedObject(it.key, it.value) }
            .sortedBy { it.deletionTime }

        var merged = local
            .modifyContent { copy(group = newRoot, deletedObjects = newDeleted) }
            .modifyBinaries { remote.binaries + it }
        val remoteMeta = remote.content.meta
        if (local.content.meta.recycleBinUuid == null && remoteMeta.recycleBinUuid != null) {
            merged = merged.modifyMeta {
                copy(recycleBinEnabled = remoteMeta.recycleBinEnabled, recycleBinUuid = remoteMeta.recycleBinUuid,
                    recycleBinChanged = remoteMeta.recycleBinChanged)
            }
        }
        val remoteIcons = remote.content.meta.customIcons
        if (remoteIcons.keys.any { it !in local.content.meta.customIcons }) {
            merged = merged.modifyMeta { copy(customIcons = remoteIcons + customIcons) }
        }

        return Result(merged, added, updated, removed, localHasMore)
    }

    private fun shouldDrop(uuid: UUID, deleted: Map<UUID, Instant>, groups: Map<UUID, Group>): Boolean {
        val del = deleted[uuid] ?: return false
        val group = groups[uuid] ?: return false
        return del >= group.modified()
    }
}
