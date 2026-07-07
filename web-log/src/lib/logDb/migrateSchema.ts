import * as idb from "idb"

export function migrateSchema(
    db: idb.IDBPDatabase<any>,
    oldVersion: number,
    newVersion: number
) {
    let v = oldVersion
    while (v !== newVersion) {
        console.debug(`Migrating db schema from v${v} to v${v + 1}`)

        switch (v) {
            case 3:
                db.deleteObjectStore("live")
                db.createObjectStore("live")

                db.createObjectStore("kv")

                db.deleteObjectStore("live_meta")
                db.deleteObjectStore("live_hash")
                break
            // No db schema changes from 1 -> 2 -> 3
            // Version number was bumped because data shape changed
            case 2:
            case 1:
                break
            default:
                throw new Error(
                    `No schema migration for version ${v}`
                )
        }

        v += 1
    }
}

export function migrationKey(version: number) {
    return "migration" + version.toString().padStart(4, "0")
}
