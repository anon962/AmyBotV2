import { Result, ValueOf } from "@/lib/utils/typeUtils"
import { v1 } from "./v1"
import { v2 } from "./v2"

export namespace v3 {
    export const {
        EventParser,
        t,
        Num,
        Words,
        Group,
        Word,
        EnemySpell,
        decompressLog,
    } = v2

    export function parseLine(
        line: string,
        parsers = Object.values(PARSERS)
    ): Result<ValueOf<HvEventMap>, string[]> {
        const errors: string[] = []

        for (const parser of parsers) {
            const [result, err] = parser.parse(line)
            if (result !== null) {
                // console.debug(line, result)
                return [result, null]
            } else if (err) {
                errors.push(err.detail)
            }
        }

        return [null, errors]
    }

    export const PARSERS = {
        ...v2.PARSERS,
        EXPLOSION: new EventParser(
            "EXPLOSION",
            `${Words("explosion")} explodes for ${Num(
                "value"
            )} ${Word("type")} damage`,
            {
                explosion: t("string"),
                value: t("number"),
                type: t("string"),
            }
        ),
    }
    type _P = typeof PARSERS
    export type HvEventMap = {
        [K in keyof _P]: v1.BaseHvEvent<
            _P[K]["schema"],
            _P[K]["name"]
        >
    }
    export type HvEvent = ValueOf<HvEventMap>

    export type LogId = v2.LogId
    export type LogMeta = v2.LogMeta
    export type LogEntry<TEvent extends HvEvent = HvEvent> =
        | { type: "event"; event: TEvent }
        | { type: "error"; detail: string }
    export interface CompleteLog {
        id: LogId
        meta: LogMeta
        compressed: false
        entries: LogEntry[]
    }
    export interface CompressedLog {
        id: LogId
        meta: LogMeta
        compressed: true
        entries: Uint8Array
    }
}
