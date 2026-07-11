import { enumerate, findNext, range } from "myutils"
import { EventGrammar } from "../eventGrammar"
import { CompleteLog } from "../logDb/schema"
import {
    CombatSummaryEventMap,
    summarizeCombatUsage,
} from "../stats/combatStats"
import { summarizeItemDrops } from "../stats/dropStats"
import { summarizeItemUsage } from "../stats/itemUsageStats"
import { parseBattleType } from "../stats/summaryStats"
import { filterEvents } from "../eventGrammar"
import { MetaSummary } from "../stats/summaryStats"
import {
    BUBBLE_VASE,
    CONSUMABLES,
    HEALTH_ITEMS,
    MANA_ITEMS,
    MATERIALS,
    SCROLLS,
    SHARDS,
    SPIRIT_ITEMS,
    TROPHIES,
} from "../ui/constants"
import { InferCollectionType } from "../utils/typeUtils"
import { _ALL_PARSERS, _isEventFrom, v91 as parsers } from "./_parsers"

export const v91 = {
    ALL_PARSERS: _ALL_PARSERS,
    isEventFrom: _isEventFrom,

    summarizeMeta: _summarizeMeta,

    summarizeItemUsage: (
        log: CompleteLog<parsers.HvEvent>,
        prices: Record<string, number>,
    ) => {
        return summarizeItemUsage(
            log,
            prices,
            (ev) =>
                ev.event_type === "PLAYER_ITEM"
                    ? { name: ev.item, count: 1 }
                    : null,
            [
                { name: "Gum & Vase", items: BUBBLE_VASE },
                { name: "Scrolls", items: SCROLLS },
                { name: "Health Items", items: HEALTH_ITEMS },
                { name: "Mana Items", items: MANA_ITEMS },
                { name: "Spirit Items", items: SPIRIT_ITEMS },
                { name: "Last Elixir", items: new Set(["Last Elixir"]) },
            ],
        )
    },

    summarizeItemDrops: _summarizeItemDrops,
    summarizeCombatUsage: _summarizeCombatUsage,
}

function _summarizeMeta(log: CompleteLog<parsers.HvEvent>): MetaSummary {
    const completionType = getCompletionType()
    const {
        battleType,
        errors: battleTypeErrors,
        round,
    } = getBattleType(completionType)

    return {
        completionType,
        battleType,
        round,
        roundIndices: getRoundIndices(),
        turnIndices: getTurnIndices(),
        eventCount: log.entries.length,
        enchants: [],
        errors: {
            ...battleTypeErrors,
            parsing: log.entries.some((x) => x.type === "error"),
        },
    }

    function getBattleType(completionType: MetaSummary["completionType"]) {
        const starts = filterEvents(log, ["ROUND_START"])
        const ends = filterEvents(log, ["ROUND_END"])

        const battleType = starts[0]?.battle_type
            ? parseBattleType(starts[0].battle_type)
            : null

        let roundMax = starts[0]?.max ? starts[0].max : null

        const roundEnds = starts.map((ev) => ev.max).filter((x) => x !== null)
        let roundEnd = roundEnds.length ? Math.max(...roundEnds) : null

        const inconsistentBattleTypes = starts
            .slice(1)
            .some((ev) => ev.battle_type !== starts[0].battle_type)

        return {
            battleType,
            round:
                roundMax && roundEnd
                    ? {
                          max: roundMax,
                          end: roundEnd,
                      }
                    : null,
            errors: {
                inconsistentBattleTypes,
                missingStart:
                    starts.length === 0 || starts.length < ends.length,
                missingEnd: completionType
                    ? completionType === "finish"
                        ? ends.length === starts.length
                        : ends.length === starts.length - 1
                    : false,
            },
        }
    }

    function getTurnIndices() {
        const evs = filterEvents(log, [
            "PLAYER_ATTACK",
            "PLAYER_SKILL",
            "PLAYER_ITEM",
            "PLAYER_MELEE",
            "SPIRIT_STANCE_START",
        ])

        return evs.flatMap((ev) => {
            // Most player actions fall under PLAYER_SKILLs like "you cast blah"
            // Exception to this is a melee attacks, which results in multiple lines like
            //    Arcane Blow hits blah for 12345 blah damage
            //    Void Strike hits blah for 12345 blah damage
            // So need to check if its a melee attack and only count it once
            if (
                ev.event_type === "PLAYER_ATTACK" &&
                ev.spell !== "Arcane Blow"
            ) {
                return []
            }

            return [ev.logIndex]
        })
    }

    function getRoundIndices() {
        return filterEvents(log, ["ROUND_START"]).reduce(
            (acc, ev) => {
                acc[ev.current ?? 1] = ev.logIndex
                return acc
            },
            {} as Record<number, number>,
        )
    }

    function getCompletionType(): MetaSummary["completionType"] {
        const evs = filterEvents(log, null)

        // Find ROUND_END
        const endMarkers = new Set(["ROUND_END", "DEFEAT", "FLEE"] as const)

        // prettier-ignore
        const cond =
            (ev: parsers.HvEvent): ev is parsers.HvEventMap[InferCollectionType<typeof endMarkers>] =>
                endMarkers.has(ev.event_type as any)

        const [end, _] = findNext(evs, cond, {
            reverse: true,
            breakOn: (ev) => ev.event_type === "ROUND_START",
        })

        switch (end?.event_type) {
            case "ROUND_END":
                return "finish"
            case "FLEE":
                return "flee"
            case "DEFEAT":
                return "die"
            default:
                return null
        }
    }
}

function _summarizeItemDrops(
    log: CompleteLog<parsers.HvEvent>,
    prices: Record<string, number>,
) {
    return summarizeItemDrops(
        log,
        prices,
        (ev: parsers.HvEvent) => {
            switch (ev.event_type) {
                case "AUTO_SALVAGE": {
                    const xs = [
                        {
                            name: ev.item,
                            count: ev.value,
                            isEquip: false,
                        } as const,
                    ]
                    if (ev.item2 && ev.value2) {
                        xs.push({
                            name: ev.item2,
                            count: ev.value2,
                            isEquip: false,
                        } as const)
                    }
                    return xs
                }
                case "AUTO_SELL": {
                    return [
                        {
                            name: "autosell",
                            count: ev.value,
                            isEquip: false,
                        },
                    ]
                }
                case "CLEAR_BONUS": {
                    return [
                        {
                            name: ev.item,
                            count: 1,
                            isEquip: true,
                        },
                    ]
                }
                case "CREDITS": {
                    return [
                        {
                            name: "Credits",
                            count: 1,
                            isEquip: false,
                        },
                    ]
                }
                case "DROP_EVENT": {
                    const item = extractNameCount(ev.item)
                    if (item) {
                        return [
                            {
                                name: item[0],
                                count: item[1],
                                isEquip: false,
                            },
                        ]
                    } else {
                        return [
                            {
                                name: ev.item,
                                count: 1,
                                isEquip: true,
                            },
                        ]
                    }
                }
                case "DROP": {
                    const item = extractNameCount(ev.item)
                    if (item) {
                        return [
                            {
                                name: item[0],
                                count: item[1],
                                isEquip: false,
                            },
                        ]
                    } else {
                        return [
                            {
                                name: ev.item,
                                count: 1,
                                isEquip: true,
                            },
                        ]
                    }
                }
                case "EVENT_ITEM": {
                    const [name, count] = extractNameCount(ev.item)!
                    return [
                        {
                            name,
                            count,
                            isEquip: false,
                        },
                    ]
                }
                case "EXPERIENCE": {
                    return [
                        {
                            name: "experience",
                            count: ev.value,
                            isEquip: false,
                        },
                    ]
                }
                case "PROFICIENCY": {
                    return [
                        {
                            name: "proficiency",
                            count: ev.value,
                            isEquip: false,
                        },
                    ]
                }
                case "SOUL_FRAG_DROP": {
                    return [
                        {
                            name: "Soul Fragment",
                            count: ev.count,
                            isEquip: false,
                        },
                    ]
                }
                case "TOKEN_BONUS": {
                    return [
                        {
                            name: ev.item,
                            count: 1,
                            isEquip: false,
                        },
                    ]
                }
                default:
                    return []
            }

            function extractNameCount(text: string) {
                let name, count

                const m = text.match(/(\d+)x? (.*)/)
                if (m) {
                    count = parseInt(m[1])
                    name = m[2]
                    return [name, count]
                } else {
                    return null
                }
            }

            // function getEquipValue(name: string) {
            //     return /(?:peerless|legendary|magnificent)/i.test(name)
            //         ? ("good" as const)
            //         : ("yes" as const)
            // }
        },
        [
            { name: "Artifacts", items: new Set(["Precursor Artifact"]) },
            { name: "Consumables", items: CONSUMABLES },
            {
                name: "Credits",
                items: new Set(["credits", "Credits", "autosell"]),
            },
            { name: "Materials", items: MATERIALS },
            { name: "Shards", items: SHARDS },
            { name: "Trophies", items: TROPHIES },
            {
                name: "Crystals",
                items: (x) => x.name.startsWith("Crystal of "),
            },
            { name: "Figurine", items: (x) => x.name.includes("Figurine") },
            { name: "Equips", items: (x) => x.isEquip },
        ],
        "Other",
    )
}

function _summarizeCombatUsage(
    log: CompleteLog<parsers.HvEvent>,
    prices: Record<string, number>,
) {
    return summarizeCombatUsage(log, {
        spell: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "cast",
            effectRef: "offense",
            mapping: (root, effects) => {
                const hits = effects.map((grp) => {
                    const attack = grp.find(
                        (ev) => ev.event_type === "PLAYER_ATTACK",
                    )
                    const miss = grp.find(
                        (ev) => ev.event_type === "ENEMY_PARRY",
                    )
                    const death = grp.find(
                        (ev) => ev.event_type === "MONSTER_DEATH",
                    )
                    return {
                        value: attack?.value ?? 0,
                        miss: !!miss,
                        kill: !!death,
                        crit:
                            attack?.multiplier_type === "crits" ||
                            attack?.multiplier_type === "blasts",
                    }
                })

                return [
                    {
                        key: (root as parsers.HvEventMap["PLAYER_SKILL"]).spell,
                        hits,
                    },
                ]
            },
        },
        heal: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "supportiveCast",
            effectRef: "supportive",
            mapping: (r, effects) => {
                const root = r as parsers.HvEventMap[
                    | "PLAYER_SKILL"
                    | "PLAYER_ITEM"]

                if (effects[0][0].event_type === "PLAYER_BUFF") {
                    return []
                }

                const heal = effects
                    .flatMap((x) => x)
                    .reduce(
                        (acc, x) => {
                            let type = ""
                            let value = 0
                            switch (x.event_type) {
                                case "CURE_RESTORE":
                                    type = "health"
                                    value = x.value
                                    break
                                case "ITEM_RESTORE":
                                    type = x.type
                                    value = x.value
                                    break
                            }

                            if (!(type in acc)) {
                                // Channeling
                                // console.error(
                                //     "Unknown heal effect from supportive cast",
                                //     x,
                                //     cast,
                                //     effects
                                // )
                                return acc
                            }

                            ;(acc as any)[type] += value
                            return acc
                        },
                        { health: 0, magic: 0, spirit: 0 },
                    )

                if (root.event_type === "PLAYER_SKILL") {
                    return [
                        {
                            key: root.spell,
                            type: "spell",
                            ...heal,
                        },
                    ]
                } else {
                    return [
                        {
                            key: root.item,
                            type: "item",
                            ...heal,
                        },
                    ]
                }
            },
        },
        passiveHeal: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "passiveHeal",
            effectRef: null,
            mapping: (root, effects) => {
                switch (root.event_type) {
                    case "EFFECT_RESTORE":
                        return [
                            {
                                key: root.effect,
                                health: 0,
                                magic: 0,
                                spirit: 0,
                                [root.type]: root.value,
                            },
                        ]
                    case "RIDDLE_RESTORE":
                        return [
                            {
                                key: "Riddlemaster",
                                health: root.hp,
                                magic: root.mp,
                                spirit: root.sp,
                            },
                        ]
                    default:
                        console.error("Unexpected root event", root)
                        return []
                }
            },
        },
        debuff: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "cast",
            effectRef: "debuff",
            mapping: (root, effects) => {
                return [
                    {
                        key: (root as parsers.HvEventMap["PLAYER_SKILL"]).spell,
                        hitCount: effects
                            .map((grp) => grp[0])
                            .filter(
                                (ev) =>
                                    (ev as parsers.HvEventMap["DEBUFF"])
                                        .name !== "Coalesced Mana",
                            ).length,
                        resistCount: 0,
                        // effects
                        // .map((grp) => grp[0])
                        // .filter(
                        //     (ev) =>
                        //         (ev as parsers.HvEventMap["DEBUFF"])
                        //             .name !== "Coalesced Mana",
                        // ).length,
                    },
                ]
            },
        },
        buff: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "supportiveCast",
            effectRef: "supportive",
            mapping: (r, effects) => {
                const root = r as parsers.HvEventMap[
                    | "PLAYER_SKILL"
                    | "PLAYER_ITEM"]

                if (!(effects[0][0].event_type === "PLAYER_BUFF")) {
                    return []
                }
                if (
                    effects.some((grp) =>
                        grp.some((ev) => ev.event_type === "ITEM_RESTORE"),
                    )
                ) {
                    return []
                }

                if (root.event_type === "PLAYER_SKILL") {
                    return [
                        {
                            key: root.spell,
                            type: "spell",
                        },
                    ]
                } else {
                    return [
                        {
                            key: root.item,
                            type: "item",
                        },
                    ]
                }
            },
        },
        spark: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "spark",
            effectRef: null,
            mapping: (root, effects) => {
                switch (root.event_type) {
                    case "SPARK_TRIGGER":
                        return [
                            {
                                key: "Spark of Life",
                            },
                        ]
                    default:
                        console.error("Unexpected root event", root)
                        return []
                }
            },
        },
        melee: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "meleeAttack",
            effectRef: "offense",
            mapping: (root, effects) => {
                const isStaffBonk =
                    root.event_type === "PLAYER_ATTACK" &&
                    root.spell === "Arcane Blow"

                if (!(root.event_type === "PLAYER_MELEE" || isStaffBonk)) {
                    return []
                }

                const summary: CombatSummaryEventMap["melee"] = {
                    key: isStaffBonk ? "Arcane Blow" : "Main Hand",
                    primaryHit: {
                        value: root.value,
                        miss: false,
                        kill: false,
                        crit:
                            root.multiplier_type === "crit" ||
                            root.multiplier_type === "crits",
                    },
                    secondaryHits: [],
                }
                for (const [idx, grp] of enumerate(effects)) {
                    const attack = grp.find(
                        (ev) => ev.event_type === "PLAYER_ATTACK",
                    )
                    const offhand = grp.find(
                        (ev) => ev.event_type === "PLAYER_OFFHAND",
                    )
                    const miss = grp.find(
                        (ev) =>
                            ev.event_type === "ENEMY_EVADE" ||
                            ev.event_type === "ENEMY_DODGE",
                    )
                    const death = grp.find(
                        (ev) => ev.event_type === "MONSTER_DEATH",
                    )

                    if (idx === 0 && !attack && !offhand) {
                        summary.primaryHit.miss = !!miss
                        summary.primaryHit.kill = !!death
                    } else {
                        summary.secondaryHits.push({
                            name:
                                // prettier-ignore
                                offhand ? "Offhand"
                                : attack ? attack.spell
                                : "Unknown",
                            value: attack?.value ?? 0,
                            miss: !!miss,
                            kill: !!death,
                            crit: attack?.multiplier_type === "crit",
                        })
                    }
                }

                return [summary]
            },
        },
        skill: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "meleeCast",
            effectRef: "offense",
            mapping: (root, effects) => {
                switch (root.event_type) {
                    case "PLAYER_ITEM":
                        const hits = effects.flatMap((grp) => {
                            const attack = grp.find(
                                (ev) => ev.event_type === "PLAYER_ATTACK",
                            )
                            if (!attack) {
                                console.error(
                                    "Expected melee skill to have attack but got nothing",
                                    effects,
                                )
                                return []
                            }

                            const parry = grp.find(
                                (ev) => ev.event_type === "ENEMY_PARRY",
                            )
                            const death = grp.find(
                                (ev) => ev.event_type === "MONSTER_DEATH",
                            )

                            return [
                                {
                                    value: attack?.value ?? 0,
                                    kill: !!death,
                                    crit: attack?.multiplier_type === "crit",
                                    parry: !!parry,
                                    monster: attack.monster,
                                },
                            ]
                        })

                        return [{ key: root.item, hits }]
                    default:
                        console.error("Unexpected root event", root)
                        return []
                }
            },
        },
        passiveAttack: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "passiveAttack",
            effectRef: null,
            mapping: (root, effects) => {
                switch (root.event_type) {
                    case "PLAYER_ATTACK":
                        return [
                            {
                                key: `${root.spell} (passive)`,
                                damage: root.value,
                                kill: effects.length > 0,
                            },
                        ]
                    case "PLAYER_SPIKE_SHIELD":
                        return [
                            {
                                key: "Spike Shield",
                                damage: root.value,
                                kill: effects.length > 0,
                            },
                        ]
                    case "EXPLOSION":
                        return [
                            {
                                key: `${root.explosion} (explosion)`,
                                damage: root.value,
                                kill: effects.length > 0,
                            },
                        ]
                    default:
                        console.error("Unexpected root event", root)
                        return []
                }
            },
        },
        riddlemaster: {
            grammar: COMBAT_GRAMMAR,
            rootRef: "riddlemaster",
            effectRef: null,
            mapping: (root, effects) => {
                return [
                    {
                        key: "Ponies",
                    },
                ]
            },
        },
    })
}

// prettier-ignore
const COMBAT_GRAMMAR = {
    cast: [
        { keys: ["PLAYER_SKILL"] },
    ],
    offense: [
        { refs: ["offenseMiss", "offenseHit"] },
    ],
    offenseMiss: [
        { keys: ["ENEMY_PARRY", "ENEMY_EVADE", "ENEMY_DODGE"] },
    ],
    offenseHit: [
        { keys: ["PLAYER_ATTACK", "PLAYER_ATTACK_2", "PLAYER_ATTACK_3", "PLAYER_OFFHAND"] },
        // Debuffs can occur an indefinite number of times
        // but currently no way to express that in the grammar
        // so just add it a bunch times as optional
        ...[...range(10)].map(() => 
            ({ keys: [
                "EFFECT_RESTORE" ,
                // "ENEMY_MISS_5" ,
                // "ENEMY_MISS_4" ,
                "ENEMY_MISS_3" ,
                "ENEMY_MISS_2" ,
                "ENEMY_MISS" ,
                "MONSTER_DEATH" ,
                "DEBUFF" ,
                "PLAYER_SPELL_ABSORBED" ,
            ] as const,
                optional: true 
            })
        ),

    ],
    debuff: [
        { keys: ["DEBUFF", "RESIST"] },
    ],
    supportiveCast: [
        { keys: ["PLAYER_SKILL", "PLAYER_ITEM"] },
    ],
    supportive: [
        { keys: ["CURE_RESTORE", "ITEM_RESTORE", "PLAYER_BUFF"] },
    ],
    meleeCast: [
        { keys: ["PLAYER_ITEM"] }
    ],
    items: [
        { keys: ["PLAYER_ITEM"] }
    ],
    passiveHeal: [
        {
            keys: ["EFFECT_RESTORE", "RIDDLE_RESTORE"]
        }
    ],
    spark: [
        {
            keys: ["SPARK_TRIGGER"]
        }
    ],
    passiveAttack: [
        {
            keys: ["PLAYER_ATTACK", "PLAYER_SPIKE_SHIELD", "EXPLOSION"]
        },
        {keys: ["MONSTER_DEATH"], optional: true}
    ],
    meleeAttack: [
        {
            keys: ["PLAYER_ATTACK", "PLAYER_MELEE"],
        }
    ],
    riddlemaster: [
        {
            keys: ["RIDDLE_MASTER"]
        }
    ]
} as const satisfies EventGrammar<parsers.HvEvent['event_type']>
