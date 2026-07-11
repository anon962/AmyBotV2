import { BaseHvEvent, EventParser, t } from "../eventParser"
import { ValueOf } from "../utils/typeUtils"

export namespace v91 {
    export type HvEvent = ValueOf<HvEventMap>
    export type HvEventMap = {
        [K in keyof _P]: BaseHvEvent<_P[K]["schema"], _P[K]["name"]>
    }
}

const Group = (name: string, patt: string) => `(?<${name}>${patt})`
const Float = (name: string) => Group(name, "\\d+(?:\\.\\d*)?")
const Mult = (...args: string[]) => Group("multiplier_type", args.join("|"))
const Num = (name: string) => Group(name, "\\d+?")
const Word = (name: string) => Group(name, "[\\w\\s\\-]+")
const Words = (name: string) => Group(name, "[\\w\\s\\- ]+")
const Monster = () => Group("monster", "[\\w\\s\\-+]+") // "New Game +" is a valid monster name

const EnemySpell = `${Monster()} ${Group(
    "spell_verb",
    "casts|uses",
)} ${Words("spell")}`

// prettier-ignore
const PARSERS = {
    // Actions
    // Erling Braut Haaland was hit for 94426 Dark damage
    // Erling Braut Haaland was crit for 200632 Dark damage
    PLAYER_ATTACK: new EventParser(
        "PLAYER_ATTACK",
        `${Monster()}(?: resists, and)? was ${Mult("hit", "crit", "glanced")} for ${Num("value")} (?:${Word("damage_type")} )?damage\\.?`,
        {
            monster: t("string"),
            multiplier_type: t("string"),
            damage_type: t("string").optional(),
            value: t("number"),
        }
    ),
    // Arcane Blow glances Ikuta Minami, which partially parries, causing 1246 points of Crushing damage
    // Arcane Blow glances Tryuu, causing 2879 points of Crushing damage.
    // Dark Strike hits Tryuu, causing 822 additional points of Dark damage.
    PLAYER_ATTACK_2: new EventParser(
        "PLAYER_ATTACK_2",
        `${Words("spell")} ${Mult("hits", "glances")} ${Monster()}, (?:${Group("parry", "which partially parries, ")})?causing ${Num("value")} (?:additional )?points of (?:${Word("damage_type")} )?damage\\.`,
        {
            spell: t("string"),
            multiplier_type: t("string"),
            monster: t("string"),
            parry: t("boolean").optional(),
            value: t("number"),
            damage_type: t("string").optional(),
        }
    ),
    PLAYER_ATTACK_3: new EventParser(
        "PLAYER_ATTACK_3",
        `${Words("spell")} hits ${Monster()} for ${Num("value")} damage.`,
        {
            spell: t("string"),
            monster: t("string"),
            value: t("number"),
        }
    ),
    PLAYER_ITEM: new EventParser(
        "PLAYER_ITEM",
        `You use ${Words("item")}\\.`,
        {
            item: t("string"),
        }
    ),
    PLAYER_SKILL: new EventParser(
        "PLAYER_SKILL",
        `You cast ${Words("spell")}\\.`,
        { spell: t("string") }
    ),
    PLAYER_MELEE: new EventParser(
        "PLAYER_MELEE",
        `You ${Mult("hit", "crit")} ${Monster()} for ${Num("value")} ${Word("damage_type")} damage\\.`,
        {
            multiplier_type: t('string'),
            monster: t("string"),
            value: t("number"),
            damage_type: t("string"),
        }
    ),
    PLAYER_COUNTER: new EventParser(
        "PLAYER_COUNTER",
        `You counter ${Monster()} for ${Num("value")} points of ${Word("damage_type")} damage\\.`,
        {
            monster: t("string"),
            value: t("number"),
            damage_type: t("string"),
        }
    ),
    PLAYER_OFFHAND: new EventParser(
        "PLAYER_OFFHAND",
        `Your offhand ${Mult("hits", "crits")} ${Monster()} for ${Num("value")} ${Word("damage_type")} damage\\.`,
        {
            multiplier_type: t('string'),
            monster: t("string"),
            value: t("number"),
            damage_type: t("string"),
        }
    ),
    PLAYER_SPELL_ABSORBED: new EventParser(
        "PLAYER_SPELL_ABSORBED",
        `Your spell is absorbed\\.`,
        {}
    ),
    PLAYER_SPIKE_SHIELD: new EventParser(
        "PLAYER_SPIKE_SHIELD",
        `Your spike shield hits ${Monster()} for ${Num("value")} (?:points of )?(?:${Word("damage_type")} )?damage\\.?`,
        {
            monster: t("string"),
            damage_type: t("string").optional(),
            value: t("number"),
        }
    ),
    SPIRIT_STANCE_START: new EventParser(
        "SPIRIT_STANCE_START",
        `Spirit Stance Engaged`,
        {}
    ),
    SPIRIT_STANCE_END: new EventParser(
        "SPIRIT_STANCE_END",
        `Spirit Stance Exhausted`,
        {}
    ),
    // Myth Android glances you, causing 466 points of Slashing damage.
    ENEMY_BASIC: new EventParser(
        "ENEMY_BASIC",
        `${Monster()} ${Mult("hits", "crits", "glances")} you(?:,(?: causing)?|${Group("parry", "; you partially parry the attack, and take")}|${Group("block", "; you partially block the attack, and take")}) ${Num("value")} points of ${Word("damage_type")} damage\\.`,
        {
            monster: t("string"),
            multiplier_type: t("string"),
            parry: t("boolean").optional(),
            block: t("boolean").optional(),
            value: t("number"),
            damage_type: t("string"),
        }
    ),
    ENEMY_EVADE: new EventParser(
        "ENEMY_EVADE",
        `${Monster()} evades your spell.`,
        {
            monster: t("string")
        }
    ),
    ENEMY_MISS: new EventParser(
        "ENEMY_MISS",
        `${Monster()} misses the attack against you.`,
        {
            monster: t("string")
        }
    ),
    ENEMY_MISS_2: new EventParser(
        "ENEMY_MISS_2",
        `You ${Mult("evade", "parry")} the attack from ${Monster()}\\.`,
        {
            multiplier_type: t("string"),
            monster: t("string"),
        }
    ),
    ENEMY_MISS_3: new EventParser(
        "ENEMY_MISS_3",
        `${Monster()} vigorously whiffs at a shadow, missing you completely.`,
        {
            monster: t("string"),
        }
    ),
    ENEMY_MISS_4: new EventParser(
        "ENEMY_MISS_4",
        `You parry the attack.`,
        {}
    ),
    // You partially block and parry the attack from Let Madvvv Eat More.
    ENEMY_MISS_5: new EventParser(
        "ENEMY_MISS_5",
        `You partially block and parry the attack from ${Monster()}.`,
        {
            monster: t("string"),
        }
    ),
    ENEMY_SKILL_ABSORB: new EventParser(
        "ENEMY_SKILL_ABSORB",
        `${EnemySpell}, but it is ${Mult("absorb")}ed\\. You gain ${Word("mp")} points of mana.`,
        {
            monster: t("string"),
            spell_verb: t("string"),
            spell: t("string"),
            multiplier_type: t("string"),
            mp: t("number"),
        }
    ),
    ENEMY_SKILL_MISS: new EventParser(
        "ENEMY_SKILL_MISS",
        `${EnemySpell} in the general direction of a shadow, missing you completely.`,
        {
            monster: t("string"),
            spell_verb: t("string"),
            spell: t("string"),
        }
    ),
    ENEMY_SKILL_MISS_2: new EventParser(
        "ENEMY_SKILL_MISS_2",
        `${EnemySpell}, but misses the attack\\.`,
        {
            monster: t("string"),
            spell_verb: t("string"),
            spell: t("string"),
        }
    ),
    // P-killer casts kore ha bokuno oinarisanda, which glances! You resist the attack, and take 1062 Holy damage.
    ENEMY_SKILL_GLANCE: new EventParser(
        "ENEMY_SKILL_GLANCE",
        `${EnemySpell}, which ${Mult("glances", "crits", "hits")}! You (?:${Group("resist", "resist the attack, and ")})?(?:${Group("parry", "partially parry the attack, and ")})?take ${Num("value")} ${Word("damage_type")} damage.`,
        {
            monster: t("string"),
            spell_verb: t("string"),
            spell: t("string"),
            multiplier_type: t("string"),
            resist: t("boolean").optional(),
            parry: t("boolean").optional(),
            value: t("number"),
            damage_type: t("string"),
        }
    ),
    ENEMY_PARRY: new EventParser(
        "ENEMY_PARRY",
        `${Monster()} ${Mult("parries")} your attack.`,
        {
            monster: t("string"),
            multiplier_type: t("string"),
        }
    ),
    ENEMY_DODGE: new EventParser(
        "ENEMY_DODGE",
        `Your attack misses its mark\\.`,
        {}
    ),

    // Effects
    PLAYER_BUFF: new EventParser(
        "PLAYER_BUFF",
        `You gain the effect ${Words("effect")}\\.`,
        { effect: t("string") }
    ),
    RIDDLE_RESTORE: new EventParser(
        "RIDDLE_RESTORE",
        `Time Bonus: Recovered ${Num("hp")} HP, ${Num("mp")} MP and ${Num("sp")} SP\\.`,
        {
            hp: t("number"),
            mp: t("number"),
            sp: t("number"),
        }
    ),
    EFFECT_RESTORE: new EventParser(
        "EFFECT_RESTORE",
        `${Words("effect")} restores ${Num("value")} points of ${Word("type")}\\.`,
        {
            effect: t("string"),
            value: t("number"),
            type: t("string"),
        }
    ),
    ITEM_RESTORE: new EventParser(
        "ITEM_RESTORE",
        `Recovered ${Num("value")} points of ${Word("type")}\\.`,
        { value: t("number"), type: t("string") }
    ),
    CURE_RESTORE: new EventParser(
        "CURE_RESTORE",
        `You are healed for ${Num("value")} Health Points\\.`,
        {
            value: t("number"),
        }
    ),

    SPIRIT_SHIELD: new EventParser(
        "SPIRIT_SHIELD",
        `Your spirit shield absorbs ${Num("damage")} points of damage from the attack into ${Num("spirit_damage")} points of spirit damage\\.`,
        {
            damage: t("number"),
            spirit_damage: t("number"),
        }
    ),
    SPARK_TRIGGER: new EventParser(
        "SPARK_TRIGGER",
        `Your Spark of Life restores you from the brink of defeat\\.`,
        {}
    ),
    DISPEL: new EventParser(
        "DISPEL",
        `The effect ${Words("effect")} was dispelled\\.`,
        {
            effect: t("string"),
        }
    ),
    COOLDOWN_EXPIRE: new EventParser(
        "COOLDOWN_EXPIRE",
        `Cooldown expired for ${Words("spell")}`,
        {
            spell: t("string"),
        }
    ),
    BUFF_EXPIRE: new EventParser(
        "DEBUFF_EXPIRE",
        `The effect ${Words("effect")} has worn off\\.`,
        {
            effect: t("string"),
        }
    ),
    RESIST: new EventParser(
        "RESIST",
        `${Monster()} resists your spell\\.`,
        {
            monster: t("string"),
        }
    ),
    DEBUFF: new EventParser(
        "DEBUFF",
        `${Monster()} gains the effect ${Words("name")}\\.`,
        {
            monster: t("string"),
            name: t("string"),
        }
    ),
    DEBUFF_EXPIRE: new EventParser(
        "DEBUFF_EXPIRE",
        `The effect ${Words("effect")} on ${Monster()} has worn off\\.`,
        {
            effect: t("string"),
            monster: t("string"),
        }
    ),
    EXPLOSION: new EventParser(
        "EXPLOSION",
        `${Words('explosion')} explodes for ${Num('value')} ${Word("type")} damage`,
        {
            explosion: t('string'),
            value: t("number"),
            type: t("string"),
        }
    ),

    // Info
    ROUND_START: new EventParser(
        "ROUND_START",
        `Initializing ${Group("battle_type", ".+?")}(?: \\\(Round ${Num("current")} / ${Num("max")}\\\))? \\.\\.\\.`,
        {
            battle_type: t("string"),
            current: t("number").optional(),
            max: t("number").optional(),
        }
    ),
    ROUND_END: new EventParser(
        "ROUND_END",
        `You are Victorious!`,
        {}
    ),
    DEFEAT: new EventParser(
        "DEFEAT",
        "You have been defeated\\.",
        {}
    ),
    FLEE: new EventParser(
        "FLEE",
        "You have escaped from the battle\\.",
        {}
    ),
    SPAWN: new EventParser(
        "SPAWN",
        `Spawned Monster ${Group("letter", "[A-Z]")}: MID=${Num("mid")} \\\(${Monster()}\\\) LV=${Num("level")} HP=${Num("hp")}`,
        {
            letter: t("string"),
            mid: t("number"),
            monster: t("string"),
            level: t("number"),
            hp: t("number"),
        }
    ),
    MONSTER_DEATH: new EventParser(
        "MONSTER_DEATH",
        `^(?!you)${Monster()} has been defeated\\.$`,
        {
            monster: t("string"),
        }
    ),
    RIDDLE_MASTER: new EventParser(
        "RIDDLE_MASTER",
        `The Riddlemaster listens.*`,
        {}
    ),

    GEM: new EventParser(
        "GEM",
        `${Monster()} drops a ${Words("type")} powerup!`,
        {
            monster: t("string"),
            type: t("string"),
        }
    ),
    CREDITS: new EventParser(
        "CREDITS",
        `You gain ${Num("value")} Credits!`,
        {
            value: t("number"),
        }
    ),
    DROP: new EventParser(
        "DROP",
        `${Monster()} dropped \\[${Group("item", ".*")}\\]`,
        {
            monster: t("string"),
            item: t("string"),
        }
    ),
    // Easter 2025
    DROP_EVENT: new EventParser(
        "DROP_EVENT",
        `You found \\[${Group("item", ".*")}\\]`,
        {
            item: t("string"),
        }
    ),
    SOUL_FRAG_DROP: new EventParser(
        "SOUL_FRAG_DROP",
        `You obtained ${Num("count")}x \\[Soul Fragments\\]`,
        {
            count: t("number"),
        }
    ),
    PROFICIENCY: new EventParser(
        "PROFICIENCY",
        `You gain ${Float("value")} points of ${Words("type")}\\.`,
        {
            value: t("number"),
            type: t("string"),
        }
    ),
    EXPERIENCE: new EventParser(
        "EXPERIENCE",
        `You gain ${Num("value")} EXP!`,
        {
            value: t("number"),
        }
    ),
    AUTO_SALVAGE: new EventParser(
        "AUTO_SALVAGE",
        `A traveling salesmoogle salvages it into ${Num("value")}x \\[${Words("item")}\\], plus \\[${Num("credits")} Credits\\] for the remains\\.`,
        {
            value: t("number"),
            item: t("string"),
            credits: t("number"),
        }
    ),
    AUTO_SELL: new EventParser(
        "AUTO_SELL",
        `A traveling salesmoogle gives you \\[${Num("value")} Credits\\] for it\\.`,
        {
            value: t("number"),
        }
    ),
    CLEAR_BONUS: new EventParser(
        "CLEAR_BONUS",
        `Battle Clear Bonus! \\[\\(?${Words("item")}\\)?\\]`,
        {
            item: t("string"),
        }
    ),
    TOKEN_BONUS: new EventParser(
        "TOKEN_BONUS",
        `Arena Token Bonus! \\[${Words("item")}\\]`,
        {
            item: t("string"),
        }
    ),
    EVENT_ITEM: new EventParser(
        "EVENT_ITEM",
        `You found a \\[${Words("item")}\\]`,
        {
            item: t("string"),
        }
    ),
    LEVEL_UP: new EventParser(
        "LEVEL_UP",
        `You have reached Level \\\((\d+)\\\)!`,
        {
            level: t("number"),
        }
    ),
    MASTERY_GAIN: new EventParser(
        "MASTERY_GAIN",
        `You gain ${Words("value")} Mastery Point!`,
        {
            value: t("string"),
        }
    ),
    POTENCY_GAIN: new EventParser(
        "POTENCY_GAIN",
        `The equipment's potential has increased by ${Num("value")} points!`,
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
    MB_USAGE: new EventParser(
        "MB_USAGE",
        `Used: ${Group("value", ".*")}`,
        {
            value: t("string"),
        }
    ),
    JPX_TURN_DIVIDER: new EventParser("JPX_TURN_DIVIDER", `-+`, {}),
    JPX_ROUND_DIVIDER: new EventParser("JPX_ROUND_DIVIDER", `\\++`, {}),
} as const

export const _ALL_PARSERS = Object.values(PARSERS)

// Run most likely parsers first
const parserFrequency = {
    DEBUFF: 13619,
    ENEMY_MISS: 11264,
    PLAYER_ATTACK: 10311,
    PLAYER_ATTACK_2: 10311,
    SPAWN: 8383,
    MONSTER_DEATH: 8383,
    PLAYER_MELEE: 6326,
    PLAYER_SKILL: 6326,
    ENEMY_BASIC: 5235,
    DROP: 4580,
    EFFECT_RESTORE: 4316,
    COOLDOWN_EXPIRE: 2065,
    SPIRIT_SHIELD: 1274,
    ROUND_START: 1000,
    ROUND_END: 1000,
    EXPERIENCE: 1000,
    CURE_RESTORE: 958,
    ENEMY_MISS_2: 851,
    ENEMY_MISS_3: 851,
    ENEMY_SKILL_MISS: 851,
    ENEMY_SKILL_MISS_2: 851,
    PLAYER_BUFF: 640,
    RESIST: 558,
    PLAYER_ITEM: 465,
    ITEM_RESTORE: 413,
    ENEMY_SKILL_SUCCESS: 374,
    DEBUFF_EXPIRE: 125,
    AUTO_SELL: 117,
    DISPEL: 96,
    SPARK_TRIGGER: 81,
    PROFICIENCY: 29,
    ENEMY_SKILL_ABSORB: 26,
    RIDDLE_MASTER: 14,
    RIDDLE_RESTORE: 14,
    GEM: 1,
    CREDITS: 1,
    PLAYER_SPIKE_SHIELD: 1,
    EXPLOSION: 1,
} as Record<string, number>

_ALL_PARSERS
    .sort(
        (a, b) =>
            (parserFrequency[a.name] ?? 0) - (parserFrequency[b.name] ?? 0),
    )
    .reverse()

type _P = typeof PARSERS

export function _isEventFrom<TParser extends ValueOf<_P>>(
    event: any,
    parser: TParser,
): event is v91.HvEventMap[TParser["name"]] {
    return event?.event_type === parser.name
}
