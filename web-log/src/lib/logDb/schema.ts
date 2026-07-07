import { HvEvent } from "../parsers"

export type HvWorld = "persistent" | "isekai"

export interface LogDbSchema {
    kv: {
        toCompress: string[]
    }
    live: Record<
        number,
        { logId: LogId; entries: LogEntry[]; isMaybeDupe: boolean }
    >
    complete: Record<string, DbLog>
}

export type LogId = string
export type ISODate = string

export interface LogMeta {
    start: ISODate
    lastUpdate: ISODate
    version: number
    world: HvWorld
}

export interface CompressedLog {
    id: LogId
    meta: LogMeta
    compressed: true
    entries: Uint8Array
}

export interface CompleteLog {
    id: LogId
    meta: LogMeta
    compressed: false
    entries: LogEntry[]
}

export type LogEntry<TEvent extends HvEvent = HvEvent> =
    | { type: "event"; event: TEvent }
    | { type: "error"; detail: string }

export type DbLog = CompleteLog | CompressedLog

export type LogDbBackup = CompleteLog[]
