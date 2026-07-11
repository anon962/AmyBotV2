from server.lib.parse_equip_name import TIERS
from config.paths import PRICES_FILE
import json
import re
from server.lib import SERVER_LOGGER


def extract_stats(evs: list[dict]):
    meta = _extract_battle_meta(evs)

    stamina_usage = meta["current_round"] / 50
    if meta["type"] == "Grindfest":
        stamina_usage += 1

    turn_idxs = _extract_turn_indices(evs)
    drops = _extract_drops(evs)
    casts = _extract_casts(evs)
    items = _extract_items(evs)
    equips = _summarize_equips(drops)
    money = _summarize_money(evs, drops, stamina_usage)
    style = _summarize_style(casts)
    num_sparks = len([ev for ev in evs if ev["event_type"] == "SPARK_TRIGGER"])

    stats = dict(
        meta=meta,
        stamina_usage=stamina_usage,
        num_turns=len(turn_idxs),
        turn_indices=turn_idxs,
        drops=drops,
        casts=casts,
        items=items,
        equips=equips,
        money=money,
        style=style,
        num_sparks=num_sparks,
    )
    return stats


def _extract_turn_indices(evs: list[dict]):
    # Most player actions fall under PLAYER_SKILLs like "you cast blah"
    # Exception to this is a melee attacks, which results in multiple lines like
    #    Arcane Blow hits blah for 12345 blah damage
    #    Void Strike hits blah for 12345 blah damage
    # So need to check if its a melee attack and only count it once
    idxs = []
    for idx, ev in enumerate(evs):
        if ev["event_type"] not in [
            # "PLAYER_ATTACK",
            "PLAYER_ATTACK_2",
            "PLAYER_ATTACK_3",
            "PLAYER_SKILL",
            "PLAYER_ITEM",
            "PLAYER_MELEE",
            "SPIRIT_STANCE_START",
        ]:
            continue

        melee_attacks = ["Arcane Blow"]
        if ev["event_type"] == "PLAYER_ATTACK_2" and ev["spell"] not in melee_attacks:
            continue
        if ev["event_type"] == "PLAYER_ATTACK_3" and ev["spell"] not in melee_attacks:
            continue

        idxs.append(idx)

    return idxs


def _extract_drops(evs: list[dict]):
    drops = dict()
    for ev in evs:
        if ev["event_type"] != "DROP":
            continue

        m = re.search("(\d+)x? (.*)", ev["item"])
        if m:
            count = int(m.group(1))
            name = m.group(2)
        else:
            count = 1
            name = ev["item"]

        drops.setdefault(name, 0)
        drops[name] += count

    return drops


def _summarize_equips(drops: dict):
    equips = []
    for name, count in drops.items():
        if "magnificent" in name.lower():
            equips.append(dict(name=name, value=1))
        elif "legendary" in name.lower():
            equips.append(dict(name=name, value=2))
        elif "peerless" in name.lower():
            equips.append(dict(name=name, value=3))

    equips.sort(key=lambda x: x["value"], reverse=True)
    equips = [x["name"] for x in equips]

    return equips


def _summarize_money(evs: list[dict], drops: dict, stamina_usage: int):
    prices = load_prices()

    def _summarize_prices(prices: dict, data: dict):
        total = 0
        for name, count in data.items():
            if name not in prices:
                if count > 1 and all(not name.startswith(x) for x in TIERS):
                    SERVER_LOGGER.warning(f"No market info for {name} ({count})")
                continue

            total += prices[name] * count

        return total

    item_usage = dict()
    for ev in evs:
        if ev["event_type"] == "PLAYER_ITEM":
            item_usage.setdefault(ev["item"], 0)
            item_usage[ev["item"]] += 1

    income = _summarize_prices(prices, drops)
    item_costs = _summarize_prices(prices, item_usage)

    stamina_cost = stamina_usage * prices["Energy Drink"] / 10
    costs = item_costs + stamina_cost

    net = income - costs

    return dict(
        net=net,
        income=income,
        expenses=costs,
    )


def _extract_casts(evs: list[dict]):
    casts = dict()

    for ev in evs:
        if ev["event_type"] != "PLAYER_SKILL":
            continue

        casts.setdefault(ev["spell"], 0)
        casts[ev["spell"]] += 1

    return casts


def _extract_items(evs: list[dict]):
    items = dict()

    for ev in evs:
        if ev["event_type"] != "PLAYER_ITEM":
            continue

        items.setdefault(ev["item"], 0)
        items[ev["item"]] += 1

    return items


def _summarize_style(casts: dict):
    casts_sorted = sorted(
        casts.items(),
        key=lambda kv: kv[1],
        reverse=True,
    )
    for name, count in casts_sorted:
        match name:
            case "Ragnarok" | "Disintegrate" | "Corruption":
                style = "Dark Mage"
                if casts.get("Imperil", 0) <= count / 4:
                    style += " (non imp)"
                break
            case "Paradise Lost" | "Banishment" | "Smite":
                style = "Holy Mage"
                if casts.get("Imperil", 0) <= count / 4:
                    style += " (non imp)"
                break
            case "Storms of Njord" | "Downburst" | "Gale":
                style = "Wind Mage"
                if casts.get("Imperil", 0) <= count / 4:
                    style += " (non imp)"
                break
            case "Wrath of Thor" | "Chained Lightning" | "Shockblast":
                style = "Elec Mage"
                if casts.get("Imperil", 0) <= count / 4:
                    style += " (non imp)"
                break
            case "Fimbulvetr" | "Blizzard" | "Freeze":
                style = "Cold Mage"
                if casts.get("Imperil", 0) <= count / 4:
                    style += " (non imp)"
                break
            case "Flames of Loki" | "Inferno" | "Fiery Blast":
                style = "Fire Mage"
                if casts.get("Imperil", 0) <= count / 4:
                    style += " (non imp)"
                break
            case "Merciful Blow" | "Vital Strike" | "Shield Bash":
                style = "One-Handed"
                break
            case "Iris Strike" | "Backstab" | "Frenzied Blows":
                style = "Dual Wield"
                break
            case "Great Cleave" | "Rending Blow" | "Shatter Strike":
                style = "Two-Handed"
                break
            case "Skyward Sword":
                style = "Niten"
                break
            case "Concussive Strike":
                style = "Bonk"
                break
    else:
        style = None

    return style


def _extract_battle_meta(evs: list[dict]):
    type = None
    type_alias = None
    min_round = None
    max_round = None
    current_round = None
    start_count = 0
    did_flee = False

    for ev in evs:
        if ev["event_type"] == "ROUND_START":
            if not min_round:
                min_round = ev["current"]
            if not type:
                type = ev["battle_type"]

            current_round = ev["current"]
            max_round = ev["max"]
            start_count += 1
        if ev["event_type"] == "FLEE":
            did_flee = True

    if (
        not min_round
        or not max_round
        or not current_round
        or start_count != max_round
        or min_round > max_round
        or current_round > max_round
        or current_round < min_round
    ):
        SERVER_LOGGER.warning(
            f"Bad log data ({type=} {current_round=} {min_round=} {max_round=} {start_count=})"
        )

    if type and (m := re.search(r"arena challenge #(\d+)", type, re.IGNORECASE)):
        arena_id = m.group(1)

        ARENA_ALIASES = {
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
        }

        type_alias = ARENA_ALIASES.get(arena_id, f"Arena {max_round}r")

    return dict(
        type=type or "???",
        type_alias=type_alias,
        max_round=max_round or 1,
        current_round=current_round or 1,
        did_flee=did_flee,
    )


def load_prices():
    prices = json.loads(PRICES_FILE.read_text())

    by_name = dict()
    for info in prices:
        if not info["sparkline"] or not info["sparkline"][0]:
            # SERVER_LOGGER.error(f"No price average in {info}")
            continue

        unit_price = info["sparkline"][0] / info["batch_size"]

        by_name[info["name"]] = unit_price

    by_name["Credits"] = 1
    by_name["Chaos Token"] = by_name["Precursor Artifact"] / 10

    return by_name
