import { BaseHvEvent } from "../parserSchema"

export type HvWorld = "persistent" | "isekai"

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

export interface CompleteLog<T extends BaseHvEvent> {
    id: LogId
    meta: LogMeta
    compressed: false
    entries: Array<LogEntry<T>>
}

export type LogEntry<TEvent extends BaseHvEvent> =
    | { type: "event"; event: TEvent }
    | { type: "error"; detail: string }
