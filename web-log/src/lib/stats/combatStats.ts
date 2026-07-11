import { groupBy, sort, sum } from "myutils"
import { EventGrammar, takeEffectsWithRoot } from "../eventGrammar"
import { CompleteLog } from "../logDb/schema"
import { BaseHvEvent } from "../eventParser"
import { EventSummaryData } from "../ui/hvlog/eventSummary"
import { K } from "vitest/dist/chunks/reporters.d.BFLkQcL6.js"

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
    const spell = summarizeByGrammar(log, categories.spell)
    const heal = summarizeByGrammar(log, categories.heal)
    const passiveHeal = summarizeByGrammar(log, categories.passiveHeal)
    const debuff = summarizeByGrammar(log, categories.debuff)
    const buff = summarizeByGrammar(log, categories.buff)
    const spark = summarizeByGrammar(log, categories.spark)
    const melee = summarizeByGrammar(log, categories.melee)
    const skill = summarizeByGrammar(log, categories.skill)
    const passiveAttack = summarizeByGrammar(log, categories.passiveAttack)
    const riddlemaster = summarizeByGrammar(log, categories.riddlemaster)

    const style = summarizeStyle(spell, melee, skill) as CombatSummary["style"]

    return {
        style,
        spell,
        heal,
        passiveHeal,
        debuff,
        buff,
        spark,
        melee,
        skill,
        passiveAttack,
        riddlemaster,
    }
}

function summarizeStyle(
    spell: EventSummaryData<SpellEvent>[],
    melee: EventSummaryData<MeleeEvent>[],
    skill: EventSummaryData<MeleeCastEvent>[],
): { primary: FightingStyle; secondary: FightingStyle | null } {
    const spellsByName = groupBy(spell, (s) => s.key)
    const skillsByName = groupBy(skill, (s) => s.key)

    const spellsSorted = sort(
        [...spellsByName.entries()].map((kv) => [kv[0], kv[1].length] as const),
        (kv) => kv[1],
        true,
    )
    const skillsSorted = sort(
        [...skillsByName.entries()].map((kv) => [kv[0], kv[1].length] as const),
        (kv) => kv[1],
        true,
    )

    let mageStyle = null
    let mageStyleWeight = 0
    for (const [spell, weight] of spellsSorted) {
        const style = MAGE_STYLES.find((x) => x.spells.has(spell))
        if (style) {
            mageStyle = style.name
            mageStyleWeight = weight
            break
        }
    }

    let meleeStyle = null
    let meleeStyleWeight = melee.length
    for (const [skill, weight] of skillsSorted) {
        const style = MELEE_STYLES.find((x) => x.skills.has(skill))
        if (style) {
            meleeStyle = style.name
            meleeStyleWeight = weight
            break
        }
    }

    const hasSecondary = (pw: number, sw: number) =>
        sw > 0 && (pw < 100 ? true : sw >= 0.5 * pw)
    const [pType, sType] =
        mageStyleWeight > meleeStyleWeight
            ? ([
                  "mage",
                  hasSecondary(mageStyleWeight, meleeStyleWeight)
                      ? "melee"
                      : null,
              ] as const)
            : ([
                  "melee",
                  hasSecondary(meleeStyleWeight, mageStyleWeight)
                      ? "mage"
                      : null,
              ] as const)

    return {
        primary:
            pType === "mage"
                ? {
                      type: pType,
                      name: mageStyle,
                  }
                : {
                      type: pType,
                      name: meleeStyle,
                  },
        secondary:
            sType === "mage"
                ? {
                      type: sType,
                      name: mageStyle,
                  }
                : sType === "melee"
                  ? {
                        type: sType,
                        name: meleeStyle,
                    }
                  : null,
    }
}

export type CombatSummary = {
    [K in keyof CombatSummaryEventMap]: Array<
        EventSummaryData<CombatSummaryEventMap[K]>
    >
} & {
    style:
        | {
              primary: FightingStyle & { type: "mage" }
              secondary: null | (FightingStyle & { type: "melee" })
          }
        | {
              primary: FightingStyle & { type: "melee" }
              secondary: null | (FightingStyle & { type: "mage" })
          }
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

const MAGE_STYLES = [
    {
        name: "Dark Mage",
        spells: new Set(["Ragnarok", "Disintegrate", "Corruption"]),
    },
    {
        name: "Holy Mage",
        spells: new Set(["Paradise Lost", "Banishment", "Smite"]),
    },
    {
        name: "Wind Mage",
        spells: new Set(["Storms of Njord", "Downburst", "Gale"]),
    },
    {
        name: "Elec Mage",
        spells: new Set(["Wrath of Thor", "Chained Lightning", "Shockblast"]),
    },
    {
        name: "Fire Mage",
        spells: new Set(["Flames of Loki", "Inferno", "Fiery Blast"]),
    },
    {
        name: "Cold Mage",
        spells: new Set(["Fimbulvetr", "Blizzard", "Freeze"]),
    },
] as const

const MELEE_STYLES = [
    {
        name: "One-Handed",
        skills: new Set(["Merciful Blow", "Vital Strike", "Shield Bash"]),
    },
    {
        name: "Dual Wield",
        skills: new Set(["Iris Strike", "Backstab", "Frenzied Blows"]),
    },
    {
        name: "Two-Handed",
        skills: new Set(["Great Cleave", "Rending Blow", "Shatter Strike"]),
    },
    { name: "Niten", skills: new Set(["Skyward Sword"]) },
    { name: "Bonk", skills: new Set(["Concussive Strike"]) },
] as const

type FightingStyle =
    | {
          type: "mage"
          name: (typeof MAGE_STYLES)[number]["name"] | null
      }
    | {
          type: "melee"
          name: (typeof MELEE_STYLES)[number]["name"] | null
      }
