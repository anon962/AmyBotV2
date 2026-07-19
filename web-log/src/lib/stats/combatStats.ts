import { sort } from "myutils"

export function summarizeStyle(
    spell: CombatSummary["spell"],
    attack: CombatSummary["attack"],
    skill: CombatSummary["skill"],
): {
    primary: FightingStyle
    secondary: FightingStyle | null
    isImperil: boolean
    name: string
} {
    const spellsSorted = sort(
        Object.entries(spell).map(
            (kv) => [kv[0], kv[1].events.logIdx.length] as const,
        ),
        (kv) => kv[1],
        true,
    )
    const skillsSorted = sort(
        Object.entries(skill).map(
            (kv) => [kv[0], kv[1].events.logIdx.length] as const,
        ),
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
    let meleeStyleWeight = attack["Attack"]?.events.logIdx.length ?? 0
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

    const isImperil =
        (spell["Imperil"]?.events.logIdx.length ?? 0) >= mageStyleWeight / 4

    const result = {
        name: "",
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
        isImperil,
    }

    result.name = result.primary.name ?? "???"
    if (result.secondary) {
        " + " + (result.secondary.name ?? "???")
    }

    return result
}

export type CombatSummary = {
    [K in keyof CombatSummaryEventMap]: Record<
        string,
        {
            key: string
            events: {
                [K2 in keyof CombatSummaryEventMap[K]]: Array<
                    CombatSummaryEventMap[K][K2]
                >
            } & { logIdx: number[] }
        }
    >
} & {
    style: (
        | {
              primary: FightingStyle & { type: "mage" }
              secondary: null | (FightingStyle & { type: "melee" })
          }
        | {
              primary: FightingStyle & { type: "melee" }
              secondary: null | (FightingStyle & { type: "mage" })
          }
    ) & {
        name: string
        isImperil: boolean
    }
} & {
    effectBlame: Record<string, string>
    downtime: Record<string, number>
    damageTaken: Record<
        string,
        {
            types: Record<string, number>
            hitCount: number
            crits: number
            glances: number
            evades: number
            partialParries?: number
            parries?: number
            partialBlocks?: number
            blocks?: number
            partialResists?: number
            resists?: number
            whiffs?: number
            absorbs?: number
        }
    >
    critMults: Array<{ count: number }>
}

export type CombatSummaryEventMap = {
    spell: SpellEvent
    heal: HealEvent
    passiveHeal: PassiveHealEvent
    debuff: DebuffEvent
    buff: BuffEvent
    spark: SparkEvent
    attack: AttackEvent
    skill: SkillEvent
    passiveAttack: PassiveAttackEvent
    riddlemaster: RiddlemasterEvent
}

type SpellEvent = {
    hitCount: number
    value: number
    miss: number
    kill: number
    crit: number
    partialResist: number
    resist: number
    glance: number
    absorb: number
}
type HealEvent = {
    type: "item" | "cast"
    health: number
    magic: number
    spirit: number
}
type PassiveHealEvent = {
    health: number
    magic: number
    spirit: number
}
type DebuffEvent = {
    hitCount: number
    partialResistCount: number
    resistCount: number
    missCount: number
}
type BuffEvent = { type: "item" | "cast" }
type SparkEvent = {}
type AttackEvent = {
    value: number
    hitCount: number
    kill: number
    crit: number
    miss: number
    partialParry: number
    parry: number
    glance: number
}
type SkillEvent = {
    hitCount: number
    value: number
    kill: number
    crit: number
    absorb: number
}
type PassiveAttackEvent = {
    damage: number
    kill: number
}
type RiddlemasterEvent = {}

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
