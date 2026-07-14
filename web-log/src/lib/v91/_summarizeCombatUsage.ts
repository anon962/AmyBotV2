import {
    CombatSummary,
    CombatSummaryEventMap,
    summarizeStyle,
} from "../stats/combatStats"
import { type v91 } from "./v91"

const enemyActions = new Set([
    "E_ATTACK",
    "E_ATTACK_PARTIAL",
    "E_ATTACK_FAIL",
    "E_MISS",
    "E_MISS_2",
    "E_MISS_3",
    "E_MISS_4",
    "E_SKILL_ABSORB",
    "E_SKILL_MISS",
    "E_SKILL_MISS_2",
    "E_SKILL_GLANCE",
])

export function _summarizeCombatUsage(
    partition: v91.LogPartition,
): CombatSummary {
    const allEvents = Object.values(partition).flatMap((cat) =>
        cat.flatMap((seq) => seq),
    )

    const passiveAttack: Array<
        CombatSummaryEventMap["passiveAttack"] & {
            key: string
            logIdx: number
            monster: string
        }
    > = []

    const spell = partition.cast.flatMap((seq) => {
        const [root, ...effects] = seq

        const mobs: Record<
            string,
            {
                value: number
                miss: boolean
                kill: boolean
                crit: boolean
                resist: boolean
                glance: boolean
                absorb: boolean
            }
        > = {}

        let newPassiveAttacks: typeof passiveAttack = []
        for (let idx = 0; idx < effects.length; idx += 1) {
            const { event, logIdx } = effects[idx]

            if (enemyActions.has(event.event_type)) {
                break
            }

            switch (event.event_type) {
                case "P_HIT":
                    mobs[event.monster] = {
                        value: event.value,
                        miss: false,
                        kill: false,
                        crit: event.multiplier_type === "crit",
                        resist: !!event.resist,
                        glance: event.multiplier_type === "glance",
                        absorb: false,
                    }
                    break
                case "P_SPELL_MISS":
                    mobs[event.monster] = {
                        value: 0,
                        miss: true,
                        kill: false,
                        crit: false,
                        resist: false,
                        glance: false,
                        absorb: false,
                    }
                    break
                case "P_SPELL_RESIST":
                    mobs[event.monster] = {
                        value: 0,
                        miss: false,
                        kill: false,
                        crit: false,
                        resist: true,
                        glance: false,
                        absorb: false,
                    }
                    break
                case "P_ABSORB":
                    mobs[event.monster] = {
                        value: 0,
                        miss: false,
                        kill: false,
                        crit: false,
                        resist: false,
                        glance: false,
                        absorb: true,
                    }
                    break
                case "P_NAMED_HIT_2":
                    newPassiveAttacks.push({
                        key: event.name,
                        logIdx,
                        damage: event.value,
                        kill: false,
                        monster: event.monster,
                    })
                    break
                case "P_EXPLOSION":
                    let monster = ""
                    let prevEffect = effects[idx - 1]
                    if (prevEffect?.event.event_type === "P_HIT") {
                        monster = prevEffect.event.monster
                    }

                    newPassiveAttacks.push({
                        key: `${event.explosion} (explosion)`,
                        logIdx,
                        damage: event.value,
                        kill: false,
                        monster: monster,
                    })
                    break
            }
        }

        for (const { event } of effects) {
            if (event.event_type === "MONSTER_DEATH" && event.monster in mobs) {
                mobs[event.monster].kill = true
            }
        }
        for (const hit of passiveAttack) {
            hit.kill = !!mobs[hit.monster ?? ""]?.kill
        }
        passiveAttack.push(...newPassiveAttacks)

        const hits = Object.values(mobs)
        if (hits.length === 0) {
            return []
        }

        return {
            logIdx: root.logIdx,
            key: root.event.spell,
            hits: hits,
        }
    })

    const healCasts = partition.cast.flatMap((seq) => {
        const [root, ...effects] = seq

        for (const { event } of effects) {
            switch (event.event_type) {
                case "P_CURE_RESTORE":
                    return [
                        {
                            logIdx: root.logIdx,
                            key: root.event.spell,
                            type: "cast",
                            health: event.value,
                            magic: 0,
                            spirit: 0,
                        } as const,
                    ]
            }
        }

        return []
    })
    const healItems = partition.item.flatMap((seq) => {
        const [root, ...effects] = seq

        for (const { event } of effects) {
            switch (event.event_type) {
                case "P_ITEM_RESTORE":
                    return [
                        {
                            logIdx: root.logIdx,
                            key: root.event.name,
                            type: "item",
                            health: 0,
                            magic: 0,
                            spirit: 0,
                            [event.type]: event.value,
                        } as const,
                    ]
            }
        }

        return []
    })

    const passiveHeal = allEvents.flatMap(({ event, logIdx }) => {
        switch (event.event_type) {
            case "EFFECT_RESTORE":
                return [
                    {
                        logIdx,
                        key: event.effect,
                        health: 0,
                        magic: 0,
                        spirit: 0,
                        [event.type]: event.value,
                    },
                ]
            case "RIDDLE_RESTORE":
                return [
                    {
                        logIdx,
                        key: "Riddlemaster",
                        health: event.hp,
                        magic: event.mp,
                        spirit: event.sp,
                    },
                ]
            default:
                return []
        }
    })

    const debuff = partition.cast.flatMap((seq) => {
        const [root, ...effects] = seq

        let hitCount = 0
        let resistCount = 0
        let missCount = 0
        for (const { event } of effects) {
            if (enemyActions.has(event.event_type)) {
                break
            }

            // Ignore damage spells that happen to apply debuff
            if (event.event_type === "P_HIT") {
                break
            }

            switch (event.event_type) {
                case "P_DEBUFF_HIT":
                    hitCount += 1
                    break
                case "P_DEBUFF_RESIST":
                    resistCount += 1
                    break
                case "P_DEBUFF_MISS":
                    missCount += 1
                    break
            }
        }

        if (hitCount + resistCount + missCount === 0) {
            return []
        }

        return {
            logIdx: root.logIdx,
            key: root.event.spell,
            hitCount,
            missCount,
            resistCount,
        }
    })

    const buffCasts = partition.cast.flatMap((seq) => {
        const [root, ...effects] = seq

        for (const { event } of effects) {
            if (enemyActions.has(event.event_type)) {
                break
            }

            switch (event.event_type) {
                case "P_BUFF_EFFECT":
                    if (event.effect === "Channeling") {
                        continue
                    }

                    return [
                        {
                            logIdx: root.logIdx,
                            key: root.event.spell,
                            type: "cast",
                        } as const,
                    ]
            }
        }

        return []
    })
    const buffItems = partition.item.flatMap((seq) => {
        const [root, ...effects] = seq

        // Dont count elixirs as buffs
        if (seq.some((ev) => ev.event.event_type === "P_ITEM_RESTORE")) {
            return []
        }

        for (const { event } of effects) {
            if (enemyActions.has(event.event_type)) {
                break
            }

            switch (event.event_type) {
                case "P_BUFF_EFFECT":
                    return [
                        {
                            logIdx: root.logIdx,
                            key: root.event.name,
                            type: "item",
                        } as const,
                    ]
            }
        }

        return []
    })

    const spark = allEvents.flatMap(({ event, logIdx }) => {
        switch (event.event_type) {
            case "SPARK_TRIGGER":
                return [
                    {
                        logIdx,
                        key: "Spark of Life",
                    },
                ]
            default:
                return []
        }
    })

    const attack = partition.attack.flatMap((seq) => {
        const [root, ...effects] = seq

        const mobs: Record<
            string,
            {
                kill: boolean
            }
        > = {}

        type PHit = CombatSummaryEventMap["attack"]["primaryHit"]
        type SHit = CombatSummaryEventMap["attack"]["secondaryHits"][number]
        const hitTemplate = {
            type: "primary",
            monster: null as string | null,
            value: 0,
            kill: false,
            crit: false,
            miss: false,
            parry: false,
            glance: false,
        } as (PHit | SHit) & {
            monster: null | string
        }
        const newHit = <T extends "primary" | "secondary" = "secondary">(
            overrides: Partial<typeof hitTemplate> & {
                type: T extends "primary" ? "primary" : SHit["type"]
            },
        ): (T extends "primary" ? PHit : SHit) & {
            monster: null | string
        } => {
            const x = {
                ...hitTemplate,
                ...overrides,
            } satisfies PHit | SHit

            if (x.monster && !(x.monster in mobs)) {
                mobs[x.monster] = { kill: false }
            }

            // @ts-ignore
            return x
        }

        let primaryHit
        switch (root.event.event_type) {
            case "P_ATTACK":
                primaryHit = newHit<"primary">({
                    type: "primary",
                    monster: root.event.monster,
                    value: root.event.value,
                    crit: root.event.multiplier_type === "crit",
                    glance: root.event.multiplier_type === "glance",
                })
                break
            case "P_MELEE_PARRY":
                primaryHit = newHit<"primary">({
                    type: "primary",
                    monster: root.event.monster,
                    parry: true,
                })
                break
            case "P_MELEE_MISS":
                primaryHit = newHit<"primary">({
                    type: "primary",
                    monster: null,
                    parry: true,
                })
                break
        }

        const secondaryHits: Array<
            SHit & {
                monster: null | string
            }
        > = []
        for (const { event } of effects) {
            switch (event.event_type) {
                // Domino
                case "P_ATTACK":
                    secondaryHits.push(
                        newHit({
                            type: "domino",
                            monster: event.monster,
                            value: event.value,
                            crit: event.multiplier_type === "crit",
                            glance: event.multiplier_type === "glance",
                        }),
                    )
                    break
                case "P_MELEE_PARRY":
                    secondaryHits.push(
                        newHit({
                            type: "domino",
                            monster: event.monster,
                            parry: true,
                        }),
                    )
                    break
                case "P_MELEE_MISS":
                    secondaryHits.push(
                        newHit({
                            type: "domino",
                            miss: true,
                        }),
                    )
                    break
                case "P_HIT":
                    console.error(
                        "Unexpected P_HIT event when root is a melee attack",
                    )
                    break
                case "P_NAMED_HIT":
                    secondaryHits.push(
                        newHit({
                            type: "strike",
                            monster: event.monster,
                            value: event.value,
                            glance: event.multiplier_type === "glances",
                            parry: !!event.parry,
                        }),
                    )
                    break
                case "P_COUNTER":
                    secondaryHits.push(
                        newHit({
                            type: "counter",
                            value: event.value,
                            monster: event.monster,
                        }),
                    )
                    break
                case "P_OFFHAND":
                    secondaryHits.push(
                        newHit({
                            type: "offhand",
                            value: event.value,
                            monster: event.monster,
                        }),
                    )
                    break
            }
        }

        for (const { event } of effects) {
            if (event.event_type === "MONSTER_DEATH" && event.monster in mobs) {
                mobs[event.monster].kill = true
            }
        }
        for (const hit of [primaryHit, ...secondaryHits]) {
            hit.kill = !!mobs[hit.monster ?? ""]?.kill
        }

        return [
            {
                logIdx: root.logIdx,
                key: root.event.event_type,
                primaryHit,
                secondaryHits,
            },
        ]
    })

    const skill = partition.skill.flatMap((seq) => {
        const [root, ...effects] = seq

        const mobs = {} as Record<string, { kill: boolean }>

        type Hit = CombatSummaryEventMap["skill"]["hits"][number] & {
            monster: string
        }
        const hits = effects.flatMap(({ event }): Hit[] => {
            if (enemyActions.has(event.event_type)) {
                return []
            }

            switch (event.event_type) {
                case "P_HIT":
                    return [
                        {
                            value: event.value,
                            monster: event.monster,
                            resist: !!event.resist,
                            crit: event.multiplier_type === "crit",
                            glance: event.multiplier_type === "glance",
                            kill: false,
                            absorb: false,
                            miss: false,
                        },
                    ]
                case "P_SPELL_MISS":
                    return [
                        {
                            value: 0,
                            monster: event.monster,
                            resist: false,
                            crit: false,
                            glance: false,
                            kill: false,
                            absorb: false,
                            miss: true,
                        },
                    ]
                case "P_SPELL_RESIST":
                    return [
                        {
                            value: 0,
                            monster: event.monster,
                            resist: true,
                            crit: false,
                            glance: false,
                            kill: false,
                            absorb: false,
                            miss: false,
                        },
                    ]
                case "P_ABSORB":
                    return [
                        {
                            value: 0,
                            monster: event.monster,
                            resist: false,
                            crit: false,
                            glance: false,
                            kill: false,
                            absorb: true,
                            miss: false,
                        },
                    ]
                default:
                    return []
            }
        })

        for (const { event } of effects) {
            if (event.event_type === "MONSTER_DEATH" && event.monster in mobs) {
                mobs[event.monster].kill = true
            }
        }
        for (const hit of hits) {
            hit.kill = !!mobs[hit.monster ?? ""]?.kill
        }

        return [
            {
                logIdx: root.logIdx,
                key: root.event.event_type,
                hits,
            },
        ]
    })

    for (const [key, grp] of Object.entries(partition)) {
        for (const seq of grp) {
            const deaths = new Set(
                seq.flatMap(({ event }) =>
                    event.event_type === "MONSTER_DEATH" ? [event.monster] : [],
                ),
            )

            for (const { event, logIdx } of seq) {
                switch (event.event_type) {
                    case "P_SPIKE_SHIELD":
                        passiveAttack.push({
                            key: "Spike Shield",
                            logIdx,
                            damage: event.value,
                            kill: deaths.has(event.monster),
                            monster: event.monster,
                        })
                        break
                }
            }
        }
    }

    const riddlemaster = partition.start.flatMap((seq) =>
        seq.some(({ event }) => event.event_type === "RIDDLE_MASTER")
            ? [
                  {
                      logIdx: seq[0].logIdx,
                      key: "Ponies" as const,
                  },
              ]
            : [],
    )

    return {
        style: summarizeStyle(spell, attack, skill) as CombatSummary["style"],
        spell,
        skill,
        attack,
        buff: [...buffCasts, ...buffItems],
        debuff,
        heal: [...healCasts, ...healItems],
        passiveHeal,
        spark,
        passiveAttack,
        riddlemaster,
    }
}
