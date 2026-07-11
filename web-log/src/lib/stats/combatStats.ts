import { sum } from "myutils"
import { EventGrammar, takeEffectsWithRoot } from "../eventGrammar"
import { CompleteLog } from "../logDb/schema"
import { BaseHvEvent } from "../parserSchema"
import { EventSummaryData } from "../ui/hvlog/eventSummary"

function summarizeByGrammar<
    TEvent extends BaseHvEvent,
    TGrammar extends EventGrammar<any>,
    TData extends Record<string, unknown> & { key: any },
>(
    log: CompleteLog<TEvent>,
    opts: CombatUsageCategoryOpts<TEvent, TGrammar, TData>,
) {
    const xs = log.entries
    const data: Array<EventSummaryData<TData>> = []

    for (let idx = 0; idx < xs.length; idx++) {
        const taken = takeEffectsWithRoot(
            opts.grammar,
            xs,
            idx,
            opts.rootRef,
            opts.effectRef,
        )
        if (!taken) {
            continue
        }

        if (taken.root.spell === "Imperil") {
            // debugger
        }

        data.push(
            ...opts.mapping(taken.root, taken.effects).map((d) => ({
                logIdx: idx,
                ...d,
            })),
        )

        idx += sum(taken.effects.map((xs) => xs.length))
    }

    return data
}

interface CombatUsageCategoryOpts<
    TEvent extends BaseHvEvent,
    TGrammar extends EventGrammar,
    TData extends Record<string, unknown> & { key: any },
> {
    grammar: TGrammar
    rootRef: keyof TGrammar & string
    effectRef: (keyof TGrammar & string) | null
    mapping: (root: TEvent, effects: TEvent[][]) => TData[]
}

export function summarizeCombatUsage<TEvent extends BaseHvEvent>(
    log: CompleteLog<TEvent>,
    categories: {
        [K in keyof CombatSummaryEventMap]: CombatUsageCategoryOpts<
            TEvent,
            any,
            CombatSummaryEventMap[K]
        >
    },
): CombatSummary {
    return {
        spell: summarizeByGrammar(log, categories.spell),
        heal: summarizeByGrammar(log, categories.heal),
        passiveHeal: summarizeByGrammar(log, categories.passiveHeal),
        debuff: summarizeByGrammar(log, categories.debuff),
        buff: summarizeByGrammar(log, categories.buff),
        spark: summarizeByGrammar(log, categories.spark),
        melee: summarizeByGrammar(log, categories.melee),
        skill: summarizeByGrammar(log, categories.skill),
        passiveAttack: summarizeByGrammar(log, categories.passiveAttack),
        riddlemaster: summarizeByGrammar(log, categories.riddlemaster),
    }
}

export type CombatSummary = {
    [K in keyof CombatSummaryEventMap]: Array<
        EventSummaryData<CombatSummaryEventMap[K]>
    >
}

export type CombatSummaryEventMap = {
    spell: SpellEvent
    heal: HealEvent
    passiveHeal: PassiveHealEvent
    debuff: DebuffEvent
    buff: BuffEvent
    spark: SparkEvent
    melee: MeleeEvent
    skill: MeleeCastEvent
    passiveAttack: PassiveAttackEvent
    riddlemaster: RiddlemasterEvent
}

type SpellEvent = {
    key: string
    hits: Array<{
        value: number
        miss: boolean
        kill: boolean
        crit: boolean
    }>
}
type HealEvent = {
    key: string
    type: "item" | "spell"
    health: number
    magic: number
    spirit: number
}
type PassiveHealEvent = {
    key: string
    health: number
    magic: number
    spirit: number
}
type DebuffEvent = {
    key: string
    hitCount: number
    resistCount: number
}
type BuffEvent = { key: string; type: "item" | "spell" }
type SparkEvent = { key: string }
type MeleeEvent = {
    key: string
    primaryHit: {
        value: number
        miss: boolean
        kill: boolean
        crit: boolean
    }
    secondaryHits: Array<{
        name: string
        value: number
        miss: boolean
        kill: boolean
        crit: boolean
    }>
}
type MeleeCastEvent = {
    key: string
    hits: Array<{
        value: number
        kill: boolean
        crit: boolean
        parry: boolean
        monster: string
    }>
}
type PassiveAttackEvent = {
    key: string
    damage: number
    kill: boolean
}
type RiddlemasterEvent = { key: "Ponies" }
