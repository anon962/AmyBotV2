export function parseBattleType(
    text: string,
): MetaSummary["battleType"] | null {
    switch (text) {
        case "Grindfest":
            return { name: "Grindfest" }

        case "Item World":
            return { name: "Item World" }

        case "random encounter":
            return { name: "random encounter" }

        default:
            const arena = text.match(/arena challenge #(\d+)/)
            if (arena) {
                return {
                    name: "Arena",
                    id: parseInt(arena[1]),
                }
            }

            const tower = text.match(/The Tower \(Floor (\d+)\)/)
            if (tower) {
                return {
                    name: `Tower`,
                    floor: parseInt(tower[1]),
                }
            }
    }

    return null
}

export interface MetaSummary {
    completionType: "finish" | "flee" | "die" | null
    battleType:
        | null
        | {
              name: "Item World" | "Grindfest" | "random encounter"
          }
        | {
              name: "Arena"
              id: number
          }
        | {
              name: "Tower"
              floor: number
          }
    battleTypeName: string
    round: {
        end: number
        max: number
    } | null
    turnIndices: number[]
    roundIndices: Record<number, number>
    eventCount: number
    enchants: string[]
    errors: {
        parsing: boolean
        inconsistentBattleTypes: boolean
        missingStart: boolean
        missingEnd: boolean
        dupes: boolean
    }
}

// export function extractIwEnchants(
//     log: CompleteLog,
//     battleType: MetaSummary["battleType"],
// ): MetaSummary["enchants"] {
//     switch (battleType?.name) {
//         case "Item World":
//             return log.entries
//                 .slice(-1000)
//                 .flatMap((entry) =>
//                     entry.type === "event" ? [entry.event] : [],
//                 )
//                 .flatMap((ev) =>
//                     ev.event_type === "ENCHANT_GAIN" ? [ev.value] : [],
//                 )
//     }

//     return []
// }

export function humanizeBattleType(
    bt: MetaSummary["battleType"],
    roundMax: number | null,
) {
    const ARENA_ALIASES = {
        "33": "Arena - DwD",
        "34": "Arena - PGC",
        "35": "Arena - SPL",
        "105": "RoB - Konata",
        "106": "RoB - Asahina",
        "107": "RoB - Asakura",
        "108": "RoB - Nagato",
        "109": "RoB - Real Life",
        "110": "RoB - Unicorn",
        "111": "RoB - FSM",
        "112": "RoB - TTT",
    } as Record<string, string>

    if (!bt) {
        return "???"
    }

    switch (bt.name) {
        case "Arena": {
            const name = ARENA_ALIASES[bt.id]
            if (name) {
                return name
            }
            const r = roundMax ?? "???"
            return `Arena ${r}r`
        }
        case "Tower":
            return `Tower ${bt.floor}f`
        default:
            return bt.name
    }
}
