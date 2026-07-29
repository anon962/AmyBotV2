# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "pyjson5",
#   "tqdm",
#   "httpx",
# ]
# ///

from pathlib import Path
from math import floor
from tqdm import tqdm
import httpx
import pyjson5
import asyncio

DATA_DIR = (Path(__file__) / ".." / ".." / ".." / "data").resolve()


async def main():
    parsed = await fetch()
    debug(parsed)
    auction(parsed)


def debug(parsed: dict):
    DEBUG_FILE = DATA_DIR / "tmp_upgrade" / "myequips.txt"

    def sort_key(eid):
        x = parsed[eid]
        name_parts = parse_equip_name(x["name"])

        norms = ["Onyx", "Ruby", "Jade", "Zircon", "Cobalt", "Amber"]
        rares = set(
            [
                *[
                    (p, s)
                    for s in [
                        "Heaven-sent",
                        "Demon-fiend",
                        "Elementalist",
                    ]
                    for p in ["Charged", "Mystic", "Radiant", "Frugal"]
                ]
            ]
        )
        weps = set(
            [
                *[
                    (p, w, s)
                    for w in ["Willow Staff"]
                    for p in ["Fiery", "Arctic", "Tempestuous", "Shocking", "Demonic"]
                    for s in [
                        "Destruction",
                        "Focus",
                    ]
                ],
                *[
                    (p, w, s)
                    for w in ["Oak Staff"]
                    for p in ["Hallowed"]
                    for s in [
                        "Focus",
                        "Heimdall",
                        "Destruction",
                    ]
                ],
            ]
        )
        if (
            name_parts["prefix"],
            name_parts["weapon_type"],
            name_parts["suffix"],
        ) in weps:
            return (
                name_parts["tier"] or "",
                name_parts["weapon_type"] or "",
                name_parts["prefix"] or "",
                name_parts["suffix"] or "",
                -x["calculations"]["fusion"]["average_stat"],
                eid or "",
            )
        elif not (
            name_parts["prefix"] in norms
            or (name_parts["prefix"], name_parts["suffix"]) not in rares
        ):
            return (
                name_parts["tier"] or "",
                name_parts["armor_type"] or "",
                name_parts["prefix"] or "",
                name_parts["suffix"] or "",
                name_parts["slot_type"] or "",
                name_parts["weapon_type"] or "",
                -x["calculations"]["fusion"]["average_stat"],
                eid or "",
            )
        else:
            return (
                name_parts["tier"] or "",
                name_parts["armor_type"] or "",
                name_parts["slot_type"] or "",
                name_parts["weapon_type"] or "",
                -x["calculations"]["fusion"]["average_stat"],
                eid or "",
            )

    eids = [eid for eid in parsed if isinstance(parsed[eid].get("level"), int)]
    eids_sorted = sorted(eids, key=sort_key)

    lines = []
    for eid in eids_sorted:
        x = parsed[eid]

        name = x["name"].replace("Legendary", "L.")

        avg = floor(x["calculations"]["fusion"]["average_stat"])
        lines.append(
            # f"[{x['key'][:4]}] (avg: {floor(avg)}, start: 50k, 0 bids) [url={_to_url(eid, x['key'])}]{name}[/url]"
            f"""
{"["}{eid}, "{avg} {name} {_to_url(eid, x['key'])}"{"]"},
            """.strip()
        )

    DEBUG_FILE.write_text("\n".join(lines))


def auction(parsed: dict):
    AUCTION_FILE = DATA_DIR / "tmp_upgrade" / "auction"
    BIDS_CONFIRM_FILE = DATA_DIR / "tmp_upgrade" / "auction_confirm"

    config = pyjson5.loads(
        (DATA_DIR / "tmp_upgrade" / "auction_config.json").read_text()
    )

    bids = pyjson5.loads((DATA_DIR / "tmp_upgrade" / "auction_bids").read_text())
    bids_by_code = dict()
    for user, code_value in bids.items():
        for code, value in code_value.items():
            value = int(value.replace("_", ""))
            bids_by_code.setdefault(code, []).append((user, value))
    confirms_by_code = dict()

    seen = set()

    def see(eid: str):
        eid = str(eid)
        if eid not in seen:
            seen.add(eid)
        else:
            raise Exception(eid)

        eq = parsed[eid]
        if not eq["is_tradeable"]:
            raise Exception(eid)

        if eq["upgrade_tiers"] and eq["upgrade_tiers"][0] > 0:
            raise Exception(eid)

    bid_codes_rem = set(bids_by_code.keys())

    def see_bid(code: str, name):
        if code in bid_codes_rem:
            bid_codes_rem.remove(code)

        confirms_by_code[code] = name

    total = [0, 0, 0]
    lines = []
    for cat in config:
        if cat["cat"]:
            lines.append("")
            lines.append(f"[b][u][size=3]{cat['cat']}[/size][/u][/b]")
            lines.append("")

        for it in cat["items"]:
            if len(it) == 0:
                lines.append("")
                continue
            elif not any(isinstance(x, list) for x in it):
                eid = it[0]
                eq = parsed[str(eid)]
                name = eq["name"].replace("Legendary", "L.")
                avg = str(floor(eq["calculations"]["fusion"]["average_stat"]))
                code = eq["key"][:4]
                other = []

                if eq["level"] < 500:
                    other.append(f"Lv{eq['level']}")
                if "HP Bonus" in eq["stats"]["misc"]:
                    other.append(
                        f"Jugg {eq["stats"]["misc"]['HP Bonus']['value'] / 2:.0f}"
                    )
                if "MP Bonus" in eq["stats"]["misc"]:
                    other.append(
                        f"Cap {eq["stats"]["misc"]['MP Bonus']['value'] / 2:.0f}"
                    )

                item_bids = sorted(
                    bids_by_code.get(code, []), key=lambda user_value: user_value[1]
                )
                see_bid(
                    code,
                    f"(avg: {str(floor(eq["calculations"]["fusion"]["average_stat"]))}) {name.replace("Peerless", "P.")}",
                )

                avg_other = f"avg: {avg}"
                if other:
                    avg_other += ", " + ", ".join(other)

                # [3afe] (avg: 187, start: 50k, 0 bids) [url=https://hentaiverse.org/equip/279367207/3afef3c275]L. Demonic Axe of the Vampire[/url]
                lines.append(
                    f"[{code}] ({avg_other}, start: 50k, {len(item_bids)} bids) [url={_to_url(eid, eq['key'])}]{name}[/url]"
                )

                total[0] += item_bids[0][1] if item_bids else 0
                total[1] += (
                    item_bids[-2][1]
                    if len(item_bids) > 1
                    else item_bids[0][1] if len(item_bids) > 0 else 0
                )
                total[2] += item_bids[-1][1] if item_bids else 0

                # if item_bids:
                #     for idx, (user, value) in enumerate(reversed(item_bids)):
                #         value_str = format(value, ",")
                #         if idx == 0:
                #             lines.append(f">>>> {'???':>10} - {user}")
                #         else:
                #             lines.append(f">>>> {value_str:>10} - {user}")
                # else:
                #     lines.append(">>>> (no bids)")

                see(eid)
            else:
                code = it[0]
                name = it[1]
                eqs = [parsed[str(x[0])] for x in it[2:]]
                min_avg = min(
                    eq["calculations"]["fusion"]["average_stat"] for eq in eqs
                )
                max_avg = max(
                    eq["calculations"]["fusion"]["average_stat"] for eq in eqs
                )

                links = [
                    f"[url={_to_url(eq['eid'], eq['key'])}][{idx+1}][/url]"
                    for idx, eq in enumerate(eqs)
                ]

                bid_count = len(bids_by_code.get(code, []))
                see_bid(code, name)

                lines.append(
                    f"[{code}] (avg: {floor(min_avg)}~{floor(max_avg)}, start: 50k, {bid_count} bids) {name} {" ".join(links)}"
                )

                [see(eq["eid"]) for eq in eqs]

    if len(bid_codes_rem) > 0:
        raise Exception(str(bid_codes_rem))

    confirm_lines = []
    for user, code_value in reversed(bids.items()):
        confirm_lines.append("\n" + user + ":\n=" + "".join(["="] * len(user)))
        for code, value in reversed(code_value.items()):
            confirm_lines.append(f"[{code}] {confirms_by_code[code]}")
            confirm_lines.append(
                f"{" " + str(value):>>15} ({len(bids_by_code[code]) -1} other bids)\n"
            )
    BIDS_CONFIRM_FILE.write_text("\n".join(confirm_lines))

    AUCTION_FILE.write_text("\n".join(lines))

    print("    ".join([format(x, ",") for x in total]))


async def fetch():
    CACHE_FILE = DATA_DIR / "tmp_upgrade" / "myequips.json"
    hvc = pyjson5.loads((DATA_DIR / "tmp_upgrade" / "hvc.json").read_text())

    try:
        parsed = pyjson5.loads(CACHE_FILE.read_text())
    except Exception:
        parsed = dict()

    missing = [eid for eid in hvc if eid not in parsed]
    if missing:
        for idx, eid in enumerate(tqdm(missing)):
            key = hvc[eid]["k"]
            resp = httpx.get(f"https://hvdata.gisadan.dev/equip?eid={eid}&key={key}")
            d = resp.json()

            parsed[eid] = d
            parsed[eid]["eid"] = int(eid)
            parsed[eid]["key"] = key

            if idx % 10 == 0:
                CACHE_FILE.write_text(pyjson5.dumps(parsed))

        CACHE_FILE.write_text(pyjson5.dumps(parsed, indent=2))

    return parsed


def parse_equip_name(name: str) -> dict:
    rem = name.lower().strip()

    try:
        tier, rem = _find(rem, TIERS, raise_on_missing=True)
        prefix, rem = _find(rem, PREFIXES)
        armor_type, rem = _find(rem, ARMOR_TYPES)
        slot_type, rem = _find(rem, SLOT_TYPES)
        weapon_type, rem = _find(rem, WEAPON_TYPES)
        suf_art, rem = _find(rem, SUFFIX_ARTICLES)
        suffix, rem = _find(rem, SUFFIXES)
    except Exception:
        raise Exception((name, rem))

    assert len(rem) == 0, (name, rem)

    return dict(
        tier=tier,
        prefix=prefix,
        armor_type=armor_type,
        slot_type=slot_type,
        weapon_type=weapon_type,
        suf_art=suf_art,
        suffix=suffix,
    )


def _to_url(eid, key):
    return f"https://hentaiverse.org/equip/{eid}/{key}"


def _find(rem: str, opts: list[str], raise_on_missing=False):
    for o in opts:
        if rem.startswith(o.lower()):
            return o, rem[len(o) :].strip()
    else:
        if raise_on_missing:
            raise ValueError()
        else:
            return None, rem


TIERS = [
    "Crude",
    "Fair",
    "Average",
    "Superior",
    "Exquisite",
    "Magnificent",
    "Legendary",
    "Peerless",
    "Ultimate",
]


PREFIXES = [
    "Onyx",
    "Mithril",
    "Ruby",
    "Jade",
    "Zircon",
    "Cobalt",
    "Amber",
    #
    "Shielding",
    "Agile",
    "Reinforced",
    "Savage",
    "Frugal",
    "Charged",
    "Radiant",
    "Mystic",
    #
    "Tempestuous",
    "Shocking",
    "Fiery",
    "Hallowed",
    "Ethereal",
    "Arctic",
    "Demonic",
]

ARMOR_TYPES = [
    "Kevlar",
    "Shade",
    "Leather",
    "Power",
    "Plate",
    "Reactive",
    "Cotton",
    "Chain",
    "Phase",
    "Ironsilk",
    "Gossamer",
    "Drakehide",
]

SLOT_TYPES = [
    #
    "Helmet",
    "Breastplate",
    "Gauntlets",
    "Leggings",
    "Boots",
    #
    "Helmet",
    "Armor",
    "Gauntlets",
    "Leggings",
    "Boots",
    #
    "Helmet",
    "Cuirass",
    "Gauntlets",
    "Greaves",
    "Sabatons",
    #
    "Cap",
    "Robe",
    "Gloves",
    "Pants",
    "Shoes",
]

WEAPON_TYPES = [
    "Willow Staff",
    "Redwood Staff",
    "Oak Staff",
    "Ebony Staff",
    "Katalox Staff",
    #
    "Force Shield",
    "Tower Shield",
    "Kite Shield",
    "Buckler",
    #
    "Axe",
    "Scythe",
    "Shortsword",
    "Swordchucks",
    "Katana",
    "Dagger",
    "Wakizashi",
    "Longsword",
    "Estoc",
    "Rapier",
    "Club",
    "Great Mace",
    "Mace",
]

SUFFIX_ARTICLES = [
    "of the",
    "of",
    "the",
]

SUFFIXES = [
    "Negation",
    "Protection",
    "Frost-born",
    "Wind-waker",
    "Destruction",
    "Thunder-child",
    "Warding",
    "Spirit-ward",
    "Fire-eater",
    "Balance",
    "Slaughter",
    "Deflection",
    "Dampening",
    "Stoneskin",
    "Earth-walker",
    "Elementalist",
    "Cheetah",
    "Thrice-blessed",
    "Fleet",
    "Focus",
    "Heaven-sent",
    "Demon-fiend",
    "Curse-weaver",
    "Owl",
    "Barrier",
    "Swiftness",
    "Turtle",
    "Vampire",
    "Stoneskin",
    "Raccoon",
    "Arcanist",
    "Fox",
    "Banshee",
    "Illithid",
    "Battlecaster",
    "Ox",
    "Nimble",
    "Shadowdancer",
    #
    "Mjolnir",
    "Fenrir",
    "Freyr",
    "Niflheim",
    "Heimdall",
    "Surtr",
]


asyncio.run(main())
