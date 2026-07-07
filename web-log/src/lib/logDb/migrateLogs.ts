import * as latest from "./logDb"
import { v1 } from "./versions/v1"
import { v2 } from "./versions/v2"
import { v3 } from "./versions/v3"
import { v4 } from "./versions/v4"

export async function migrateCompleteLogs(
    logs: any[],
    oldVersion: number,
    { world }: { world?: latest.HvWorld } = {}
): Promise<any[]> {
    console.debug("Migrating logs from version", oldVersion, logs)

    switch (oldVersion) {
        case 3: {
            if (!world) {
                throw new Error(
                    "Migration from version 3 to 4 requires world information"
                )
            }

            const result = []

            for (let log of logs as Array<
                v3.CompleteLog | v3.CompressedLog
            >) {
                if (log.compressed) {
                    log = await v3.decompressLog(log)
                }

                result.push(l_3_4(log, world))
            }

            return result
        }
        case 2: {
            const result = []

            for (let log of logs as Array<
                v2.CompleteLog | v2.CompressedLog
            >) {
                if (log.compressed) {
                    log = await v2.decompressLog(log)
                }

                result.push(l_2_3(log))
            }

            return result
        }
        case 1: {
            return (logs as v1.CompleteLog[]).map((log) => l_1_2(log))
        }
        default: {
            throw new Error(
                `Failed to migrate logs from version ${oldVersion}`
            )
        }
    }
}

function l_3_4(
    log: v3.CompleteLog,
    world: v4.HvWorld
): v4.CompleteLog {
    return {
        ...log,
        meta: {
            ...log.meta,
            version: 4,
            world,
        },
        entries: log.entries.map((x) => {
            switch (x.type) {
                case "error":
                    // Try reparsing error lines
                    const line = x.detail.match(
                        "No matching parser for (.*)"
                    )?.[1]
                    if (line) {
                        const p = v3.PARSERS
                        const [result, _] = v3.parseLine(line, [
                            p.ENEMY_SKILL_MISS_2,
                        ])

                        if (result) {
                            return {
                                type: "event",
                                event: result as any,
                            }
                        }
                    }

                    return x
                case "event":
                    switch (x.event.event_type) {
                        case "ENEMY_SKILL_MISS_2":
                            return {
                                type: "event",
                                event: {
                                    event_type: "ENEMY_SKILL_MISS_2",
                                    monster: x.event.monster,
                                    spell: x.event.skill,
                                    spell_verb: "casts",
                                } satisfies v4.HvEventMap["ENEMY_SKILL_MISS_2"],
                            }
                        default:
                            return x
                    }
                default:
                    return x
            }
        }),
        compressed: false,
    }
}

function l_2_3(log: v2.CompleteLog): v3.CompleteLog {
    return {
        ...log,
        entries: log.entries.map((x) => {
            switch (x.type) {
                case "error":
                    // Try reparsing error lines
                    const line = x.detail.match(
                        "No matching parser for (.*)"
                    )?.[1]
                    if (line) {
                        const p = v3.PARSERS
                        const [result, _] = v3.parseLine(line, [
                            p.AUTO_SALVAGE,
                            p.EXPLOSION,
                        ])

                        if (result) {
                            return {
                                type: "event",
                                event: result,
                            }
                        }
                    }

                    return x
                case "event":
                default:
                    return x
            }
        }),
        compressed: false,
    }
}

function l_1_2(log: v1.CompleteLog): v2.CompleteLog {
    return {
        ...log,
        entries: log.entries.map((x) => {
            switch (x.type) {
                case "error":
                    // Try reparsing error lines
                    const line = x.detail.match(
                        "No matching parser for (.*)"
                    )?.[1]
                    if (line) {
                        const p = v2.PARSERS
                        const [result, _] = v2.parseLine(line, [
                            p.POTENCY_GAIN,
                            p.ENCHANT_GAIN,
                            p.DROP_EVENT,
                        ])

                        if (result) {
                            return {
                                type: "event",
                                event: result,
                            }
                        }
                    }

                    return x
                case "event":
                default:
                    return x
            }
        }),
        compressed: false,
    }
}
