import { Result, ValueOf } from "@/lib/utils/typeUtils"
import { v1 } from "./v1"
import { v3 } from "./v3"

export namespace v4 {
    export const {
        EventParser,
        t,
        Num,
        Words,
        Group,
        Word,
        decompressLog,
        EnemySpell,
    } = v3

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
        ...v3.PARSERS,
        ENEMY_SKILL_MISS_2: new EventParser(
            "ENEMY_SKILL_MISS_2",
            `${EnemySpell}, but misses the attack\\.`,
            {
                monster: t("string"),
                spell_verb: t("string"),
                spell: t("string"),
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
    export type HvWorld = "persistent" | "isekai"

    export type LogId = v3.LogId
    export type LogMeta = {
        start: string
        lastUpdate: string
        version: number
        world: HvWorld
    }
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
