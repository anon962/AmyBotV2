import { decompressGzip } from "../../utils/miscUtils"
import { Result, ValueOf } from "../../utils/typeUtils"
import { v1 } from "./v1"

// @todo: make generation of this automatic

export namespace v2 {
    export const {
        t,
        EventParser,
        Num,
        Words,
        Group,
        Word,
        EnemySpell,
    } = v1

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

    export type LogDbSchema = v1.LogDbSchema

    export const PARSERS = {
        ...v1.PARSERS,
        POTENCY_GAIN: new EventParser(
            "POTENCY_GAIN",
            `The equipment's potential has increased by ${Num(
                "value"
            )} points!`,
            {
                value: t("number"),
            }
        ),
        ENCHANT_GAIN: new EventParser(
            "ENCHANT_GAIN",
            `Unlocked innate potential: ${Words("value")}`,
            {
                value: t("string"),
            }
        ),
        DROP_EVENT: new EventParser(
            "DROP_EVENT",
            `You found \\[${Group("item", ".*")}\\]`,
            {
                item: t("string"),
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

    export async function decompressLog(
        log: CompressedLog
    ): Promise<CompleteLog> {
        const entries = JSON.parse(
            await decompressGzip([log.entries])
        )
        return {
            ...log,
            compressed: false,
            entries,
        }
    }

    export type LogId = v1.LogId
    export type LogMeta = v1.LogMeta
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
