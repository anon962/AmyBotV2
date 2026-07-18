import { CompleteLog } from "../logDb/schema"
import {
    CombatSummary,
    CombatSummaryEventMap,
    summarizeStyle,
} from "../stats/combatStats"
import { type v91 } from "./v91"
import { type v91 as parsers } from "./_parsers"
import { enumerate } from "myutils"
import { humanizeBattleType } from "../stats/metaStats"

const enemyActions = new Set([
    "E_ATTACK",
    "E_ATTACK_PARTIAL",
    "E_MISS",
    "E_MISS_2",
    "E_MISS_3",
    "E_MISS_4",
    "E_MISS_5",
    "E_S_ABSORB",
    "E_S_MISS",
    "E_S_MISS_2",
    "E_SPELL_HIT",
    "E_SKILL_HIT",
])

export function _summarizeCombatUsage(
    log: CompleteLog<parsers.HvEvent>,
    partition: v91.LogPartition,
): CombatSummary & { hasDupeError: boolean } {
    const effectBlame: Record<string, string> = {}
    const blamedCasts = new Set<string>()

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

        let hits: Array<{
            value: number
            miss: boolean
            kill: boolean
            crit: boolean
            resist: boolean
            glance: boolean
            absorb: boolean
        }> = []

        const pushNewHit = (
            hit: Partial<(typeof hits)[number]> & {
                value: number
                kill: boolean
            },
        ) => {
            hits.push({
                miss: false,
                crit: false,
                resist: false,
                glance: false,
                absorb: false,
                ...hit,
            })
        }

        let isEnemyPhase = false
        let newPassiveAttacks: typeof passiveAttack = []
        for (let idx = 0; idx < effects.length; idx += 1) {
            const { event, logIdx } = effects[idx]

            if (enemyActions.has(event.event_type)) {
                isEnemyPhase = true
            }

            const kill = effects[idx + 1]?.event.event_type === "MONSTER_DEATH"

            switch (event.event_type) {
                case "P_HIT":
                    if (!isEnemyPhase)
                        pushNewHit({
                            value: event.value,
                            miss: false,
                            kill,
                            crit: event.multiplier_type === "crit",
                            resist: !!event.resist,
                            glance: event.multiplier_type === "glanced",
                            absorb: false,
                        })
                    break
                case "P_SPELL_MISS":
                    if (!isEnemyPhase)
                        pushNewHit({
                            value: 0,
                            miss: true,
                            kill,
                            crit: false,
                            resist: false,
                            glance: false,
                            absorb: false,
                        })
                    break
                case "P_SPELL_RESIST":
                    if (!isEnemyPhase)
                        pushNewHit({
                            value: 0,
                            miss: false,
                            kill,
                            crit: false,
                            resist: true,
                            glance: false,
                            absorb: false,
                        })
                    break
                case "P_ABSORB":
                    if (!isEnemyPhase)
                        pushNewHit({
                            value: 0,
                            miss: false,
                            kill,
                            crit: false,
                            resist: false,
                            glance: false,
                            absorb: true,
                        })
                    break
            }
        }

        passiveAttack.push(...newPassiveAttacks)

        if (hits.length === 0) {
            return []
        }

        return {
            logIdx: root.logIdx,
            key: root.event.spell,
            hits,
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

        if (!(root.event.spell in blamedCasts)) {
            const firstHit = effects.find(
                ({ event }) => event.event_type === "P_DEBUFF_HIT",
            ) as v91.LogPartitionEntry<"P_DEBUFF_HIT">
            if (firstHit) {
                blamedCasts.add(root.event.spell)
                effectBlame[firstHit.event.name] = root.event.spell
            }
        }

        let hitCount = 0
        let partialResistCount = 0
        let resistCount = 0
        let missCount = 0
        for (const { event, logIdx } of effects) {
            if (enemyActions.has(event.event_type)) {
                break
            }

            // Ignore damage spells that happen to apply debuff
            if (event.event_type === "P_HIT") {
                break
            }

            switch (event.event_type) {
                case "P_DEBUFF_HIT":
                    // Ignore secondary debuffs like Coalesced Mana
                    if (root.event.spell !== effectBlame[event.name]) {
                        break
                    }

                    hitCount += 1
                    break
                case "P_DEBUFF_RESIST":
                    partialResistCount += 1
                    break
                // case "P_DEBUFF_MISS":
                //     resistCount += 1
                //     break
                case "P_SPELL_RESIST":
                    resistCount += 1
                    break
            }
        }

        if (hitCount + partialResistCount + resistCount + missCount === 0) {
            return []
        }

        return {
            logIdx: root.logIdx,
            key: root.event.spell,
            hitCount,
            missCount,
            partialResistCount,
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

        let realRoot = root as any as v91.PartitionEntry<
            Exclude<(typeof root)["event"]["event_type"], "P_DEBUFF_HIT">
        >
        if (root.event.event_type === "P_DEBUFF_HIT") {
            // @ts-ignore
            realRoot = effects.find(
                ({ event }) => event.event_type !== "P_DEBUFF_HIT",
            )!
        }

        type PHit = CombatSummaryEventMap["attack"]["primaryHit"]
        type SHit = CombatSummaryEventMap["attack"]["secondaryHits"][number]
        const hitTemplate = {
            type: "Attack",
            monster: null as string | null,
            value: 0,
            kill: false,
        } as (PHit | SHit) & {
            monster: null | string
        }
        const newHit = (
            overrides: Partial<typeof hitTemplate>,
        ): (PHit | SHit) & {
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
        switch (realRoot.event.event_type) {
            case "P_ATTACK":
                primaryHit = newHit({
                    type: "Main Hand",
                    monster: realRoot.event.monster,
                    value: realRoot.event.value,
                    crit: realRoot.event.multiplier_type === "crit",
                    glance: realRoot.event.multiplier_type === "glance",
                })
                break
            case "P_MELEE_PARRY":
                primaryHit = newHit({
                    type: "Main Hand",
                    monster: realRoot.event.monster,
                    parry: true,
                })
                break
            case "P_MELEE_MISS":
                primaryHit = newHit({
                    type: "Main Hand",
                    monster: null,
                    parry: true,
                })
                break
            default:
                throw new Error()
        }

        const secondaryHits: Array<
            SHit & {
                monster: null | string
            }
        > = []
        for (const { event, logIdx } of effects) {
            if (logIdx === realRoot.logIdx) {
                continue
            }

            switch (event.event_type) {
                // Domino
                case "P_ATTACK":
                    secondaryHits.push(
                        newHit({
                            type: "Domino Strike",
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
                            type: "Domino Strike",
                            monster: event.monster,
                            parry: true,
                        }),
                    )
                    break
                case "P_MELEE_MISS":
                    secondaryHits.push(
                        newHit({
                            type: "Domino Strike",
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
                            type: event.name,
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
                            type: "Counter",
                            value: event.value,
                            monster: event.monster,
                        }),
                    )
                    break
                case "P_OFFHAND":
                    secondaryHits.push(
                        newHit({
                            type: "Offhand",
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
                key: "",
                primaryHit,
                secondaryHits,
            },
        ]
    })

    const skill = partition.skill.flatMap((seq) => {
        const [root, ...effects] = seq

        type Hit = CombatSummaryEventMap["skill"]["hits"][number] & {
            monster: string
        }
        const hits: Array<Hit> = []

        let isEnemyPhase = false

        for (let idx = 0; idx < effects.length; idx++) {
            const kill = effects[idx + 1]?.event.event_type === "MONSTER_DEATH"

            const event = effects[idx].event
            if (enemyActions.has(event.event_type)) {
                isEnemyPhase = true
            }

            switch (event.event_type) {
                case "P_HIT":
                    if (!isEnemyPhase)
                        hits.push({
                            value: event.value,
                            monster: event.monster,
                            crit: event.multiplier_type === "crit",
                            kill,
                            absorb: false,
                        })
                    break
                case "P_ABSORB":
                    if (!isEnemyPhase)
                        hits.push({
                            value: 0,
                            monster: event.monster,
                            crit: false,
                            kill,
                            absorb: true,
                        })
                    break
                case "P_MERCY":
                    if (!isEnemyPhase)
                        hits.push({
                            value: event.value,
                            monster: event.monster,
                            crit: false,
                            kill,
                            absorb: false,
                        })
                    break
            }
        }

        return [
            {
                logIdx: root.logIdx,
                key: root.event.name,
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

            for (let idx = 0; idx < seq.length; idx++) {
                const { event, logIdx } = seq[idx]
                const kill = seq[idx + 1]?.event.event_type === "MONSTER_DEATH"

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
                    case "P_NAMED_HIT_2":
                        passiveAttack.push({
                            key: event.name,
                            logIdx,
                            damage: event.value,
                            kill,
                            monster: event.monster,
                        })
                        break
                    case "P_EXPLOSION":
                        let monster = ""
                        let prevEffect = seq[idx - 1]
                        if (prevEffect?.event.event_type === "P_HIT") {
                            monster = prevEffect.event.monster
                        }

                        passiveAttack.push({
                            key: `${event.explosion} (explosion)`,
                            logIdx,
                            damage: event.value,
                            kill,
                            monster: monster,
                        })
                        break
                }
            }
        }
    }

    const cds = new Set<string>()
    const noCd = new Set<string>()
    const confirmedCd = new Set<string>()
    const downtime: Record<string, number> = {}
    let hasDupeError = false
    for (const [idx, x] of enumerate(log.entries)) {
        if (x.type === "error") {
            continue
        }

        const { event } = x
        if (
            event.event_type === "P_CAST" ||
            event.event_type === "P_ITEM_OR_SKILL"
        ) {
            const k = event.event_type === "P_CAST" ? event.spell : event.name

            if (noCd.has(k)) {
            } else if (cds.has(k)) {
                cds.delete(k)
                noCd.add(k)
                delete downtime[k]
                if (confirmedCd.has(k)) {
                    hasDupeError = true
                    // console.log(
                    //     "del",
                    //     k,
                    //     log.entries.slice(idx - 50, idx + 50).map((x) => x.event),
                    // )
                }
            } else {
                cds.add(k)
            }
        } else if (event.event_type === "P_CD_EXPIRE") {
            cds.delete(event.spell)
            confirmedCd.add(event.spell)
        } else if (event.event_type === "ROUND_START") {
            for (const k of cds) {
                downtime[k] ??= 0
                downtime[k] += 1
            }
        }
    }

    for (const k of Object.keys(downtime)) {
        if (!confirmedCd.has(k)) {
            delete downtime[k]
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

    const damageTaken: CombatSummary["damageTaken"] = {}
    {
        const push = (
            k: string,
            v: {
                damage?: { value: number; type: string }
                crits?: boolean
                glances?: boolean
                evades?: boolean
                partialParries?: boolean
                parries?: boolean
                partialBlocks?: boolean
                blocks?: boolean
                partialResists?: boolean
                resists?: boolean
                whiffs?: boolean
                absorbs?: boolean
            },
        ) => {
            damageTaken[k] ??= {
                types: {},
                hitCount: 0,
                glances: 0,
                evades: 0,
                crits: 0,
            }
            const tgt = damageTaken[k]

            v["crits"] ??= false
            v["glances"] ??= false
            v["evades"] ??= false

            tgt["hitCount"] += 1

            if ("damage" in v) {
                tgt["types"][v.damage!.type] ??= 0
                tgt["types"][v.damage!.type] += v.damage!.value
            }

            for (const kv of Object.entries(v)) {
                switch (kv[0]) {
                    case "damage":
                        break
                    default:
                        // @ts-ignore
                        tgt[kv[0]] ??= 0
                        // @ts-ignore
                        tgt[kv[0]] += kv[1] ? 1 : 0
                }
            }
        }

        for (const [idx, entry] of enumerate(log.entries)) {
            if (entry.type === "error") {
                continue
            }
            const { event: ev } = entry

            switch (ev.event_type) {
                case "SPIRIT_SHIELD":
                    break
                case "E_ATTACK":
                    push("Attack", {
                        damage: { value: ev.value, type: ev.damage_type },
                        crits: ev.multiplier_type === "crits",
                        glances: ev.multiplier_type === "glances",
                    })
                    break
                case "E_ATTACK_PARTIAL":
                    push("Attack", {
                        damage: { value: ev.value, type: ev.damage_type },
                        crits: ev.multiplier_type === "crits",
                        glances: ev.multiplier_type === "glances",
                        partialBlocks: !!ev.block,
                        partialParries: !!ev.parry,
                    })
                    break
                case "E_MISS":
                    push("Attack", {
                        partialBlocks: !!ev.partial_block,
                        blocks: !ev.partial_block,
                        partialParries: !!ev.partial_parry,
                        parries: !ev.partial_parry,
                    })
                    break
                case "E_MISS_2":
                    push("Attack", {
                        blocks: ev.multiplier_type === "block",
                        parries: ev.multiplier_type === "parry",
                    })
                    break
                case "E_MISS_3":
                    push("Attack", {
                        whiffs: true,
                    })
                    break
                case "E_MISS_4":
                    push("Attack", {
                        evades: true,
                    })
                    break
                case "E_MISS_5":
                    push("Attack", {
                        partialBlocks: !!ev.partial_block,
                        blocks: !ev.partial_block,
                        partialResists: !!ev.partial_resist,
                        resists: !ev.partial_resist,
                    })
                    break
                case "E_S_ABSORB":
                    push(ev.verb === "casts" ? "Spell" : "Skill", {
                        absorbs: true,
                    })
                    break
                case "E_S_MISS":
                    push(ev.verb === "casts" ? "Spell" : "Skill", {
                        whiffs: true,
                    })
                    break
                case "E_S_MISS_2":
                    push(ev.verb === "casts" ? "Spell" : "Skill", {
                        evades: true,
                    })
                    break
                case "E_SPELL_HIT":
                    push("Spell", {
                        damage: { value: ev.value, type: ev.damage_type },
                        crits: ev.multiplier_type === "crits",
                        glances: ev.multiplier_type === "glances",
                        partialBlocks: !!ev.block,
                        partialResists: !!ev.resist,
                    })
                    break
                case "E_SKILL_HIT":
                    push("Skill", {
                        damage: { value: ev.value, type: ev.damage_type },
                        crits: ev.multiplier_type === "crits",
                        glances: ev.multiplier_type === "glances",
                        partialBlocks: !!ev.block,
                        partialParries: !!ev.parry,
                    })
                    break
            }
        }
    }

    const critMults: CombatSummary["critMults"] = []
    {
        const push = (n: number) => {
            for (let idx = 0; idx < n; idx++) {
                critMults[idx] ??= {
                    count: 0,
                }
            }
            critMults[n - 1].count += 1
        }

        for (const seq of [...partition.attack, ...partition.skill]) {
            for (const entry of seq) {
                const { event: ev } = entry
                switch (ev.event_type) {
                    case "P_HIT":
                    case "P_ATTACK":
                    case "P_OFFHAND":
                        push(ev.crit_mult ?? 1)
                        break
                }
            }
        }
    }

    return {
        style: summarizeStyle(spell, attack, skill) as CombatSummary["style"],
        effectBlame,
        downtime,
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
        hasDupeError,
        damageTaken,
        critMults,
    }
}
