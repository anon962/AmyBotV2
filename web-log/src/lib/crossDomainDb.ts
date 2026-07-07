import { GM } from "vite-plugin-monkey/dist/client"
import { AppConfig } from "./app/app"
import { LogEntry, LogId, LogMeta } from "./logDb/schema"

export interface CrossDomainSchema {
    latestPending: LogId
    pending: Record<
        LogId,
        {
            id: LogId
            meta: LogMeta
        }
    >
    live: Record<
        number,
        { logId: LogId; entries: LogEntry[]; isMaybeDupe: boolean }
    >

    config: { version: number; config: AppConfig }
}

export async function getCrossDomain<
    T extends keyof CrossDomainSchema
>(key: T): Promise<CrossDomainSchema[T] | null> {
    return (await GM.getValue(key)) ?? null
}

export async function setCrossDomain<
    T extends keyof CrossDomainSchema
>(key: T, value: CrossDomainSchema[T]) {
    await GM.setValue(key, value)
    return value
}

export async function deleteCrossDomain<
    T extends keyof CrossDomainSchema
>(key: T) {
    return await GM.deleteValue(key)
}
