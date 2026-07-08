import json
from server.lib.parse_log.stats import extract_stats
import re
from typing import Any, Optional
from server.lib import SERVER_LOGGER


HvEvent = dict[str, Any]


def parse_log_cached(db, log: str, id: str):
    r = db.execute(
        """
        SELECT data
        FROM battle_logs_cache
        WHERE id = ?
        """,
        [id],
    ).fetchone()

    if not r:
        data = parse_log(log)
        db.execute(
            """
            INSERT OR REPLACE INTO battle_logs_cache (
                id, data
            ) VALUES (
                ?, ?
            )
            """,
            [id, json.dumps(data)],
        )
        db.commit()
    else:
        data = json.loads(r["data"])

    return data


def parse_log(log: str):
    lines = log.strip().split("\n")

    evs = []
    for ln in lines:
        result, errors = parse_line(ln)

        if result:
            evs.append(result)
        else:
            evs.append(
                dict(
                    event_type="UNKNOWN",
                    line=ln,
                    errors=errors,
                )
            )
            for e in errors or []:
                SERVER_LOGGER.error(e)

    stats = extract_stats(evs)

    return dict(
        **stats,
        events=evs,
    )


class SchemaTerm:
    def __init__(self, type):
        self.type = type
        self.isOptional = False

    def optional(self):
        self.isOptional = True
        return self

    def required(self):
        self.isOptional = False
        return self


t = lambda type: SchemaTerm(type)


class ParseError(Exception):
    pass


class EventParser:
    def __init__(self, name: str, raw_patt: str, schema: dict):
        self.name = name
        self.patt = re.compile(raw_patt)
        self.schema = schema

    def parse(self, line: str) -> tuple[Optional[HvEvent], Optional[str]]:
        match = self.patt.fullmatch(line)
        if match is None:
            return None, None

        groups = match.groupdict()
        ev: HvEvent = dict(event_type=self.name)
        try:
            for k, term in self.schema.items():
                d = groups.get(k)

                if d is None:
                    if not term.isOptional:
                        raise ParseError(
                            f"Schema property {k} for event {self.name} was not captured in {self.patt.pattern}. Line {line}"
                        )
                    ev[k] = d
                    continue

                if term.type == "string":
                    ev[k] = str(d)
                elif term.type == "number":
                    try:
                        ev[k] = float(d) if "." in d else int(d)
                    except ValueError:
                        raise ParseError(
                            f"NaN for {k} in event {self.name} from raw value {d}. Source {self.patt.pattern}. Line {line}"
                        )
                elif term.type == "boolean":
                    ev[k] = bool(d)

            return ev, None
        except ParseError as e:
            return None, str(e)


def parse_line(
    line: str,
    parsers: Optional[list[EventParser]] = None,
) -> tuple[HvEvent, None] | tuple[None, list[str]]:
    line = line.strip()
    parsers = ALL_PARSERS if parsers is None else parsers
    errors: list[str] = []

    for parser in parsers:
        result, err = parser.parse(line)
        if result is not None:
            return result, None
        elif err:
            errors.append(err)

    return None, errors


def is_event_from(event: Any, parser: EventParser) -> bool:
    return bool(event) and event.get("event_type") == parser.name


def group(name: str, patt: str) -> str:
    return f"(?P<{name}>{patt})"


def flt(name: str) -> str:
    return group(name, r"\d+(?:\.\d*)?")


def mult(*args: str) -> str:
    return group("multiplier_type", "|".join(args))


def num(name: str) -> str:
    return group(name, r"\d+?")


def word(name: str) -> str:
    return group(name, r"[\w\s\-]+")


def words(name: str) -> str:
    return group(name, r"[\w\s\- ]+")


def monster() -> str:
    return group("monster", r"[\w\s\-+]+")  # "New Game +" is a valid monster name


ENEMY_SPELL = f"{monster()} {group('spell_verb', 'casts|uses')} {words('spell')}"


PARSERS: dict[str, EventParser] = {
    ## Actions
    # Erling Braut Haaland was hit for 94426 Dark damage
    # Erling Braut Haaland was crit for 200632 Dark damage
    "PLAYER_ATTACK": EventParser(
        "PLAYER_ATTACK",
        rf"{monster()} {group("resist", "resists, and ")}?was {mult('hit', 'crit', 'glanced')} for {num('value')} (?:{word('damage_type')} )?damage\.?",
        {
            "monster": t("string"),
            "resist": t("boolean").optional(),
            "multiplier_type": t("string"),
            "damage_type": t("string").optional(),
            "value": t("number"),
        },
    ),
    # Arcane Blow glances Ikuta Minami, which partially parries, causing 1246 points of Crushing damage
    # Arcane Blow glances Tryuu, causing 2879 points of Crushing damage.
    # Dark Strike hits Tryuu, causing 822 additional points of Dark damage.
    "PLAYER_ATTACK_2": EventParser(
        "PLAYER_ATTACK_2",
        rf"{words('spell')} {mult('hits', 'glances')} {monster()}, (?:{group("parry", "which partially parries, ")})?causing {num('value')} (?:additional )?points of (?:{word('damage_type')} )?damage\.",
        {
            "spell": t("string"),
            "multiplier_type": t("string"),
            "monster": t("string"),
            "parry": t("boolean").optional(),
            "value": t("number"),
            "damage_type": t("string").optional(),
        },
    ),
    "PLAYER_ATTACK_3": EventParser(
        "PLAYER_ATTACK_3",
        rf"{words('spell')} hits {monster()} for {num('value')} damage.",
        {
            "spell": t("string"),
            "monster": t("string"),
            "value": t("number"),
        },
    ),
    "PLAYER_ITEM": EventParser(
        "PLAYER_ITEM",
        rf"You use {words('item')}\.",
        {"item": t("string")},
    ),
    "PLAYER_SKILL": EventParser(
        "PLAYER_SKILL",
        rf"You cast {words('spell')}\.",
        {"spell": t("string")},
    ),
    "PLAYER_MELEE": EventParser(
        "PLAYER_MELEE",
        rf"You {mult('hit', 'crit')} {monster()} for {num('value')} {word('damage_type')} damage\.",
        {
            "multiplier_type": t("string"),
            "monster": t("string"),
            "value": t("number"),
            "damage_type": t("string"),
        },
    ),
    "PLAYER_COUNTER": EventParser(
        "PLAYER_COUNTER",
        rf"You counter {monster()} for {num('value')} points of {word('damage_type')} damage\.",
        {
            "monster": t("string"),
            "value": t("number"),
            "damage_type": t("string"),
        },
    ),
    "PLAYER_OFFHAND": EventParser(
        "PLAYER_OFFHAND",
        rf"Your offhand {mult('hits', 'crits')} {monster()} for {num('value')} {word('damage_type')} damage\.",
        {
            "multiplier_type": t("string"),
            "monster": t("string"),
            "value": t("number"),
            "damage_type": t("string"),
        },
    ),
    "PLAYER_SPELL_ABSORBED": EventParser(
        "PLAYER_SPELL_ABSORBED",
        r"Your spell is absorbed\.",
        {},
    ),
    "PLAYER_SPIKE_SHIELD": EventParser(
        "PLAYER_SPIKE_SHIELD",
        rf"Your spike shield hits {monster()} for {num('value')} (?:points of )?"
        rf"(?:{word('damage_type')} )?damage\.?",
        {
            "monster": t("string"),
            "damage_type": t("string").optional(),
            "value": t("number"),
        },
    ),
    "SPIRIT_STANCE_START": EventParser(
        "SPIRIT_STANCE_START", r"Spirit Stance Engaged", {}
    ),
    "SPIRIT_STANCE_END": EventParser(
        "SPIRIT_STANCE_END", r"Spirit Stance Exhausted", {}
    ),
    "ENEMY_BASIC": EventParser(
        "ENEMY_BASIC",
        # Myth Android glances you, causing 466 points of Slashing damage.
        rf"{monster()} {mult('hits', 'crits', 'glances')} you(?:,(?: causing)?|{group('parry', '; you partially parry the attack, and take')}|{group('block', '; you partially block the attack, and take')}) {num('value')} points of {word('damage_type')} damage\.",
        {
            "monster": t("string"),
            "multiplier_type": t("string"),
            "parry": t("boolean").optional(),
            "block": t("boolean").optional(),
            "value": t("number"),
            "damage_type": t("string"),
        },
    ),
    "ENEMY_EVADE": EventParser(
        "ENEMY_EVADE",
        rf"{monster()} evades your spell.",
        {"monster": t("string")},
    ),
    "ENEMY_MISS": EventParser(
        "ENEMY_MISS",
        rf"{monster()} misses the attack against you.",
        {"monster": t("string")},
    ),
    "ENEMY_MISS_2": EventParser(
        "ENEMY_MISS_2",
        rf"You {mult('evade', 'parry')} the attack from {monster()}\.",
        {
            "multiplier_type": t("string"),
            "monster": t("string"),
        },
    ),
    "ENEMY_MISS_3": EventParser(
        "ENEMY_MISS_3",
        rf"{monster()} vigorously whiffs at a shadow, missing you completely.",
        {
            "monster": t("string"),
        },
    ),
    "ENEMY_MISS_4": EventParser(
        "ENEMY_MISS_4",
        rf"You parry the attack.",
        {},
    ),
    # You partially block and parry the attack from Let Madvvv Eat More.
    "ENEMY_MISS_5": EventParser(
        "ENEMY_MISS_4",
        rf"You partially block and parry the attack from {monster()}.",
        {
            "monster": t("string"),
        },
    ),
    "ENEMY_SKILL_ABSORB": EventParser(
        "ENEMY_SKILL_ABSORB",
        rf"{ENEMY_SPELL}, but it is {mult('absorb')}ed\. You gain {word('mp')} points of mana.",
        {
            "monster": t("string"),
            "spell_verb": t("string"),
            "spell": t("string"),
            "multiplier_type": t("string"),
            "mp": t("number"),
        },
    ),
    "ENEMY_SKILL_MISS": EventParser(
        "ENEMY_SKILL_MISS",
        rf"{ENEMY_SPELL} in the general direction of a shadow, missing you completely.",
        {
            "monster": t("string"),
            "spell_verb": t("string"),
            "spell": t("string"),
        },
    ),
    "ENEMY_SKILL_MISS_2": EventParser(
        "ENEMY_SKILL_MISS_2",
        rf"{ENEMY_SPELL}, but misses the attack\.",
        {
            "monster": t("string"),
            "spell_verb": t("string"),
            "spell": t("string"),
        },
    ),
    # P-killer casts kore ha bokuno oinarisanda, which glances! You resist the attack, and take 1062 Holy damage.
    "ENEMY_SKILL_GLANCE": EventParser(
        "ENEMY_SKILL_GLANCE",
        rf"{ENEMY_SPELL}, which {mult('glances', 'crits', 'hits')}! You (?:{group('resist', 'resist the attack, and ')})?(?:{group('parry', 'partially parry the attack, and ')})?take {num('value')} {word('damage_type')} damage.",
        {
            "monster": t("string"),
            "spell_verb": t("string"),
            "spell": t("string"),
            "multiplier_type": t("string"),
            "resist": t("boolean").optional(),
            "parry": t("boolean").optional(),
            "value": t("number"),
            "damage_type": t("string"),
        },
    ),
    "ENEMY_PARRY": EventParser(
        "ENEMY_PARRY",
        rf"{monster()} {mult('parries')} your attack.",
        {"monster": t("string"), "multiplier_type": t("string")},
    ),
    "ENEMY_DODGE": EventParser("ENEMY_DODGE", r"Your attack misses its mark\.", {}),
    # Effects
    "PLAYER_BUFF": EventParser(
        "PLAYER_BUFF",
        rf"You gain the effect {words('effect')}\.",
        {"effect": t("string")},
    ),
    "RIDDLE_RESTORE": EventParser(
        "RIDDLE_RESTORE",
        rf"Time Bonus: Recovered {num('hp')} HP, {num('mp')} MP and {num('sp')} SP\.",
        {"hp": t("number"), "mp": t("number"), "sp": t("number")},
    ),
    "EFFECT_RESTORE": EventParser(
        "EFFECT_RESTORE",
        rf"{words('effect')} restores {num('value')} points of {word('type')}\.",
        {"effect": t("string"), "value": t("number"), "type": t("string")},
    ),
    "ITEM_RESTORE": EventParser(
        "ITEM_RESTORE",
        rf"Recovered {num('value')} points of {word('type')}\.",
        {"value": t("number"), "type": t("string")},
    ),
    "CURE_RESTORE": EventParser(
        "CURE_RESTORE",
        rf"You are healed for {num('value')} Health Points\.",
        {"value": t("number")},
    ),
    "SPIRIT_SHIELD": EventParser(
        "SPIRIT_SHIELD",
        rf"Your spirit shield absorbs {num('damage')} points of damage from the attack "
        rf"into {num('spirit_damage')} points of spirit damage\.",
        {"damage": t("number"), "spirit_damage": t("number")},
    ),
    "SPARK_TRIGGER": EventParser(
        "SPARK_TRIGGER",
        r"Your Spark of Life restores you from the brink of defeat\.",
        {},
    ),
    "DISPEL": EventParser(
        "DISPEL",
        rf"The effect {words('effect')} was dispelled\.",
        {"effect": t("string")},
    ),
    "COOLDOWN_EXPIRE": EventParser(
        "COOLDOWN_EXPIRE",
        rf"Cooldown expired for {words('spell')}",
        {"spell": t("string")},
    ),
    "BUFF_EXPIRE": EventParser(
        "DEBUFF_EXPIRE",
        rf"The effect {words('effect')} has worn off\.",
        {"effect": t("string")},
    ),
    "RESIST": EventParser(
        "RESIST",
        rf"{monster()} resists your spell\.",
        {"monster": t("string")},
    ),
    "DEBUFF": EventParser(
        "DEBUFF",
        rf"{monster()} gains the effect {words('name')}\.",
        {"monster": t("string"), "name": t("string")},
    ),
    "DEBUFF_EXPIRE": EventParser(
        "DEBUFF_EXPIRE",
        rf"The effect {words('effect')} on {monster()} has worn off\.",
        {"effect": t("string"), "monster": t("string")},
    ),
    "EXPLOSION": EventParser(
        "EXPLOSION",
        rf"{words('explosion')} explodes for {num('value')} {word('type')} damage",
        {"explosion": t("string"), "value": t("number"), "type": t("string")},
    ),
    # Info
    "ROUND_START": EventParser(
        "ROUND_START",
        rf"Initializing {group('battle_type', '.+?')}"
        rf"(?: \(Round {num('current')} / {num('max')}\))? \.\.\.",
        {
            "battle_type": t("string"),
            "current": t("number").optional(),
            "max": t("number").optional(),
        },
    ),
    "ROUND_END": EventParser("ROUND_END", r"You are Victorious!", {}),
    "DEFEAT": EventParser("DEFEAT", r"You have been defeated\.", {}),
    "FLEE": EventParser("FLEE", r"You have escaped from the battle\.", {}),
    "SPAWN": EventParser(
        "SPAWN",
        rf"Spawned Monster {group('letter', '[A-Z]')}: MID={num('mid')} "
        rf"\({monster()}\) LV={num('level')} HP={num('hp')}",
        {
            "letter": t("string"),
            "mid": t("number"),
            "monster": t("string"),
            "level": t("number"),
            "hp": t("number"),
        },
    ),
    "MONSTER_DEATH": EventParser(
        "MONSTER_DEATH",
        rf"^(?!you){monster()} has been defeated\.$",
        {"monster": t("string")},
    ),
    "RIDDLE_MASTER": EventParser("RIDDLE_MASTER", r"The Riddlemaster listens.*", {}),
    "GEM": EventParser(
        "GEM",
        rf"{monster()} drops a {words('type')} powerup!",
        {"monster": t("string"), "type": t("string")},
    ),
    "CREDITS": EventParser(
        "CREDITS",
        rf"You gain {num('value')} Credits!",
        {"value": t("number")},
    ),
    "DROP": EventParser(
        "DROP",
        rf"{monster()} dropped \[{group('item', '.*')}\]",
        {"monster": t("string"), "item": t("string")},
    ),
    # Easter 2025
    "DROP_EVENT": EventParser(
        "DROP_EVENT",
        rf"You found \[{group('item', '.*')}\]",
        {"item": t("string")},
    ),
    "SOUL_FRAG_DROP": EventParser(
        "SOUL_FRAG_DROP",
        rf"You obtained {num('count')}x \[Soul Fragments\]",
        {"count": t("number")},
    ),
    "PROFICIENCY": EventParser(
        "PROFICIENCY",
        rf"You gain {flt('value')} points of {words('type')}\.",
        {"value": t("number"), "type": t("string")},
    ),
    "EXPERIENCE": EventParser(
        "EXPERIENCE",
        rf"You gain {num('value')} EXP!",
        {"value": t("number")},
    ),
    "AUTO_SALVAGE": EventParser(
        "AUTO_SALVAGE",
        rf"A traveling salesmoogle salvages it into {num('value')}x \[{words('item')}\], plus \[{num('credits')} Credits\] for the remains\.",
        {
            "value": t("number"),
            "item": t("string"),
            "credits": t("number"),
        },
    ),
    "AUTO_SELL": EventParser(
        "AUTO_SELL",
        rf"A traveling salesmoogle gives you \[{num('value')} Credits\] for it\.",
        {"value": t("number")},
    ),
    "CLEAR_BONUS": EventParser(
        "CLEAR_BONUS",
        rf"Battle Clear Bonus! \[\(?{words('item')}\)?\]",
        {"item": t("string")},
    ),
    "TOKEN_BONUS": EventParser(
        "TOKEN_BONUS",
        rf"Arena Token Bonus! \[{words('item')}\]",
        {"item": t("string")},
    ),
    "EVENT_ITEM": EventParser(
        "EVENT_ITEM",
        rf"You found a \[{words('item')}\]",
        {"item": t("string")},
    ),
    "LEVEL_UP": EventParser(
        "LEVEL_UP",
        r"You have reached Level \((\d+)\)!",  # note: unnamed group, ported as-is from source
        {"level": t("number")},
    ),
    "MASTERY_GAIN": EventParser(
        "MASTERY_GAIN",
        rf"You gain {words('value')} Mastery Point!",
        {"value": t("string")},
    ),
    "POTENCY_GAIN": EventParser(
        "POTENCY_GAIN",
        rf"The equipment's potential has increased by {num('value')} points!",
        {"value": t("number")},
    ),
    "ENCHANT_GAIN": EventParser(
        "ENCHANT_GAIN",
        rf"Unlocked innate potential: {words('value')}",
        {"value": t("string")},
    ),
    "MB_USAGE": EventParser(
        "MB_USAGE",
        rf"Used: {group('value', '.*')}",
        {"value": t("string")},
    ),
    "JPX_TURN_DIVIDER": EventParser("JPX_TURN_DIVIDER", rf"-+", dict()),
    "JPX_ROUND_DIVIDER": EventParser("JPX_ROUND_DIVIDER", rf"\++", dict()),
}
print(PARSERS["PLAYER_ATTACK_2"].patt)

ALL_PARSERS: list[EventParser] = list(PARSERS.values())

# Run most likely parsers first
PARSER_FREQUENCY: dict[str, int] = {
    "DEBUFF": 13619,
    "ENEMY_MISS": 11264,
    "PLAYER_ATTACK": 10311,
    "PLAYER_ATTACK_2": 10311,
    "SPAWN": 8383,
    "MONSTER_DEATH": 8383,
    "PLAYER_MELEE": 6326,
    "PLAYER_SKILL": 6326,
    "ENEMY_BASIC": 5235,
    "DROP": 4580,
    "EFFECT_RESTORE": 4316,
    "COOLDOWN_EXPIRE": 2065,
    "SPIRIT_SHIELD": 1274,
    "ROUND_START": 1000,
    "ROUND_END": 1000,
    "EXPERIENCE": 1000,
    "CURE_RESTORE": 958,
    "ENEMY_MISS": 851,
    "ENEMY_MISS_2": 851,
    "ENEMY_MISS_3": 851,
    "ENEMY_SKILL_MISS": 851,
    "ENEMY_SKILL_MISS_2": 851,
    "PLAYER_BUFF": 640,
    "RESIST": 558,
    "PLAYER_ITEM": 465,
    "ITEM_RESTORE": 413,
    # "ENEMY_SKILL_SUCCESS": 374,
    "DEBUFF_EXPIRE": 125,
    "AUTO_SELL": 117,
    "DISPEL": 96,
    "SPARK_TRIGGER": 81,
    "PROFICIENCY": 29,
    "ENEMY_SKILL_ABSORB": 26,
    "RIDDLE_MASTER": 14,
    "RIDDLE_RESTORE": 14,
    "GEM": 1,
    "CREDITS": 1,
    "PLAYER_SPIKE_SHIELD": 1,
    "EXPLOSION": 1,
}

ALL_PARSERS.sort(key=lambda p: PARSER_FREQUENCY.get(p.name, 0))
ALL_PARSERS.reverse()
