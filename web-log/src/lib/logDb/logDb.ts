import * as idb from "idb"
import { group, isEqual, sort } from "radash"
import { GM, GM_getValue } from "vite-plugin-monkey/dist/client"
import { CrossDomainSchema } from "../crossDomainDb"
import {
    compressGzip,
    concatArrays,
    decompressGzip,
    uuidWithFallback,
} from "../utils/miscUtils"
import { ValueOf } from "../utils/typeUtils"
import { readUrl } from "../utils/userscriptUtils"
import { migrateCompleteLogs } from "./migrateLogs"
import { migrateSchema, migrationKey } from "./migrateSchema"
import { sendSyncRequest } from "./runSyncListener"
import {
    CompleteLog,
    CompressedLog,
    DbLog,
    HvWorld,
    LogDbSchema,
    LogEntry,
    LogId,
} from "./schema"

const STORAGE_KEY_PERSISTENT = "HvLog"
const STORAGE_KEY_ISEKAI = "HvLog_isekai"

export const LOG_DATA_VERSION = 4
const LOG_SCHEMA_VERSION = 4

export class LogDb {
    world: HvWorld

    constructor({
        world,
    }: {
        world?: HvWorld
    } = {}) {
        this.world =
            world ?? (readUrl().isIsekai ? "isekai" : "persistent")
    }

    private async connect(): Promise<
        idb.IDBPDatabase<RawLogDbSchema>
    > {
        const db = await idb.openDB<RawLogDbSchema>(
            this.world === "persistent"
                ? STORAGE_KEY_PERSISTENT
                : STORAGE_KEY_ISEKAI,
            LOG_SCHEMA_VERSION,
            {
                upgrade(
                    db,
                    oldVersion,
                    newVersion,
                    transaction,
                    event
                ) {
                    console.debug(
                        "Upgrading schema from",
                        oldVersion,
                        "to",
                        newVersion
                    )
                    const isNewDb = oldVersion === 0
                    if (isNewDb) {
                        db.createObjectStore("kv")
                        db.createObjectStore("complete", {
                            keyPath: "id",
                        })
                        db.createObjectStore("live")
                    } else {
                        migrateSchema(db, oldVersion, newVersion!)
                    }
                },
            }
        )

        return db
    }

    async flushLiveLogs({
        frame,
    }: {
        frame?: HTMLIFrameElement
    } = {}): Promise<void> {
        let externalEntries =
            (await this.getCrossDomain("live")) ?? {}

        if (frame) {
            const { live } = await sendSyncRequest(
                frame.contentWindow!,
                "ReadLive",
                { world: this.world }
            )
            externalEntries = {
                ...externalEntries,
                ...live,
            }
        }

        const activeLogId =
            (await this.getCrossDomain("latestPending")) ?? ""

        const metaMap = (await this.getCrossDomain("pending")) ?? {}
        await this.flushLiveLogInner(
            externalEntries,
            metaMap,
            activeLogId
        )

        if (frame) {
            await sendSyncRequest(frame.contentWindow!, "ClearLive", {
                world: this.world,
            })
        }
    }

    private async flushLiveLogInner(
        externalEntries: LogDbSchema["live"],
        metaMap: CrossDomainSchema["pending"],
        activeLogId: LogId
    ): Promise<void> {
        const db = await this.connect()

        // Read turn logs
        const allTurns = Object.entries({
            ...externalEntries,
            ...(await this.readLiveLog()),
        }).map(([k, v]) => [parseFloat(k), v] as const)

        // Group logs by id
        const byId = group(allTurns, (x) => x[1].logId)
        delete byId[activeLogId]

        for (const [logId, turns] of Object.entries(byId)) {
            const { meta } = metaMap[logId] ?? {}
            if (!meta) {
                console.error(
                    "No metadata to flush log with",
                    logId,
                    metaMap,
                    turns
                )
                continue
            }

            // Sort by timestamp
            const sorted = sort(turns!, ([ts, _]) => ts).map(
                ([_, x]) => x
            )

            // Attempt dedupe
            const filtered: LogEntry[][] = []
            for (let idx = 0; idx < sorted.length; idx++) {
                const { entries, isMaybeDupe } = sorted[idx]

                if (filtered.length > 0 && isMaybeDupe) {
                    const prev = filtered[filtered.length - 1]
                    if (isEqual(prev, entries)) {
                        continue
                    }
                    filtered.push(entries)
                } else {
                    filtered.push(entries)
                }
            }

            // @todo: keep entries grouped by turn
            const flattened = filtered.flatMap((xs) => xs)

            // Dump log
            const writeTxn = db.transaction(
                ["complete", "live", "kv"],
                "readwrite"
            )
            const log: CompleteLog = {
                id: uuidWithFallback(),
                meta,
                compressed: false,
                entries: flattened,
            }
            await writeTxn.objectStore("complete").put(log)
        }

        // Clear
        await this.clearLiveLog()

        await this.deleteLiveMeta(Object.keys(byId))
    }

    async clearLiveLog(activeLogId?: LogId): Promise<void> {
        activeLogId =
            activeLogId ??
            (await this.getCrossDomain("latestPending")) ??
            ""

        // Clear idb
        {
            const txn = (await this.connect()).transaction(
                "live",
                "readwrite"
            )
            const liveKeys = await txn.store.getAllKeys()
            for (const key of liveKeys) {
                const x = (await txn.store.get(key))!
                if (x.logId === activeLogId) {
                    continue
                }
                await txn.store.delete(key)
            }
        }

        // Clear cross domain storage
        {
            const live = (await this.getCrossDomain("live")) ?? {}
            for (const [key, x] of Object.entries(live)) {
                if (x.logId === activeLogId) continue
                delete live[key as any]
            }
            await this.setCrossDomain("live", live)
        }
    }

    async appendToLiveLog(
        entries: LogEntry[],
        isMaybeDupe: boolean,
        useCrossDomainStorage: boolean
    ): Promise<void> {
        // Get-or-create log id
        let logId = await this.getCrossDomain("latestPending")
        if (!logId) {
            logId = await this.setCrossDomain(
                "latestPending",
                uuidWithFallback()
            )
        }

        // Insert lines
        if (!useCrossDomainStorage) {
            const db = await this.connect()
            const txn = db.transaction(["live", "kv"], "readwrite")
            await txn
                .objectStore("live")
                .put({ logId, entries, isMaybeDupe }, Date.now())
        } else {
            const live = (await this.getCrossDomain("live")) ?? {}

            let key = Date.now()
            while (key in live) key += 1
            live[key] = { logId, entries, isMaybeDupe }

            await this.setCrossDomain("live", live)
        }

        // Update metadata
        await this.updateLiveMeta(logId)
    }

    private async updateLiveMeta(id: LogId) {
        const pending = (await this.getCrossDomain("pending")) ?? {}

        const now = new Date().toISOString()

        pending[id] = {
            id,
            meta: {
                start: now,
                version: LOG_DATA_VERSION,
                world: this.world,
                ...(pending[id]?.meta as any),
                lastUpdate: now,
            },
        }

        await this.setCrossDomain("pending", pending)
    }

    private async deleteLiveMeta(ids: LogId[]) {
        const pending = (await this.getCrossDomain("pending")) ?? {}

        for (const id of ids) {
            delete pending[id]
        }

        await this.setCrossDomain("pending", pending)
    }

    async getLogIds(): Promise<string[]> {
        const db = await this.connect()
        return await db.getAllKeys("complete")
    }

    async getLog(id: LogId): Promise<CompleteLog> {
        const db = await this.connect()

        const rawLog = (await db.get("complete", id))!
        let log: CompleteLog = rawLog?.compressed
            ? await decompressLog(rawLog)
            : rawLog

        // Apply migration
        let needsUpdate = false

        let v =
            log.meta.version ?? (await this.getDefaultLogVersion())!

        while (v < LOG_DATA_VERSION) {
            needsUpdate = true
            ;[log] = await migrateCompleteLogs([log], v, {
                world: this.world,
            })
            v += 1
        }

        if (needsUpdate) {
            await this.putLog(log)
        }

        return log
    }

    async compressAllLogs() {
        const db = await this.connect()

        const toCompress = new Set(
            ((await db.get("kv", "toCompress")) ??
                []) as LogDbSchema["kv"]["toCompress"]
        )

        for (const id of toCompress.values()) {
            const log = await db.get("complete", id)
            if (!log || log.compressed) continue

            console.debug("Compressing", log.id, log.meta)
            const compressed = await compressLog(log)

            await this.putLog(compressed)
        }

        const txn = db.transaction("kv", "readwrite")
        let update = ((await txn.store.get("toCompress")) ??
            []) as LogDbSchema["kv"]["toCompress"]
        update = update.filter((id) => !toCompress.has(id))
        await txn.store.put(update, "toCompress")
    }

    async putLog(log: DbLog) {
        await this.putAllLogs([log])
    }

    async putAllLogs(logs: DbLog[]) {
        const db = await this.connect()

        const txn = db.transaction(["kv", "complete"], "readwrite")

        for (const log of logs) {
            await txn.objectStore("complete").put(log)

            if (!log.compressed) {
                const toCompress = ((await txn
                    .objectStore("kv")
                    .get("toCompress")) ??
                    []) as LogDbSchema["kv"]["toCompress"]
                toCompress.push(log.id)
                await txn
                    .objectStore("kv")
                    .put(toCompress, "toCompress")
            }
        }
    }

    async readLiveLog(txn?: idb.IDBPTransaction<RawLogDbSchema>) {
        txn = txn ?? (await this.connect()).transaction(["live"])

        let timestamps = await txn.objectStore("live").getAllKeys()
        const xs: LogDbSchema["live"] = {}
        for (const ts of timestamps) {
            xs[ts] = (await txn.objectStore("live").get(ts))!
        }

        return xs
    }

    async deleteLogs(ids: LogId[]) {
        const txn = (await this.connect()).transaction(
            "complete",
            "readwrite"
        )
        for (const id of ids) {
            await txn.store.delete(id)
        }
    }

    async markOutOfBattle() {
        await this.deleteCrossDomain("latestPending")
    }

    private _defaultLogVersion: number | null = null
    private async getDefaultLogVersion() {
        if (this._defaultLogVersion === null) {
            const db = await this.connect()
            const stores = new Set(db.objectStoreNames as any)
            let v
            if (stores.has(migrationKey(3))) {
                v = 3
            } else if (stores.has(migrationKey(2))) {
                v = 2
            } else if (stores.has(migrationKey(1))) {
                v = 1
            }

            this._defaultLogVersion = this._defaultLogVersion ?? 3
        }

        return this._defaultLogVersion
    }

    private getCrossDomainKey(key: keyof CrossDomainSchema) {
        const prefix =
            this.world === "persistent"
                ? STORAGE_KEY_PERSISTENT
                : STORAGE_KEY_ISEKAI
        return prefix + "_" + key
    }
    private async getCrossDomain<T extends keyof CrossDomainSchema>(
        key: T
    ): Promise<CrossDomainSchema[T] | null> {
        const rawKey = this.getCrossDomainKey(key)
        return await GM_getValue(rawKey)
    }
    private async setCrossDomain<T extends keyof CrossDomainSchema>(
        key: T,
        value: CrossDomainSchema[T]
    ) {
        const rawKey = this.getCrossDomainKey(key)
        await GM.setValue(rawKey, value)
        return value
    }
    private async deleteCrossDomain<
        T extends keyof CrossDomainSchema
    >(key: T) {
        const rawKey = this.getCrossDomainKey(key)
        return await GM.deleteValue(rawKey)
    }
}

async function decompressLog(
    log: CompressedLog
): Promise<CompleteLog> {
    const entries = JSON.parse(await decompressGzip([log.entries]))
    return {
        ...log,
        compressed: false,
        entries,
    }
}

async function compressLog(log: CompleteLog): Promise<CompressedLog> {
    const asStr = JSON.stringify(log.entries)
    const asArrays = await compressGzip(asStr)
    const asSingleArray = concatArrays(asArrays)

    return {
        ...log,
        compressed: true,
        entries: asSingleArray,
    }
}

type RawLogDbSchema = {
    [K in keyof LogDbSchema]: {
        key: keyof LogDbSchema[K]
        value: ValueOf<LogDbSchema[K]>
    }
}
