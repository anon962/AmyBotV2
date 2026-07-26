from server.utils.discord import color_crop
from PIL.Image import Resampling
from bot.lib.preview_cog.thread_preview import _round_corners
from datetime import datetime
from config.paths import DATA_DIR
import httpx
from PIL import Image
from html2image import Html2Image

# async def format_battle_log_preview(url: str):
#     """
#     @ Grindfest
#     Dark Mage • 4424 turns • 4 Sparks
#     +44kc (= 293k - 203k)
#     # Legendary Cursed Staff of Pray
#     # Magnificent Holy Bow of Fenrir
#     """
#     resp = await httpx.AsyncClient().get(url)
#     d = resp.json()
#     p = d["parsed"]

#     style_turns_sparks = []
#     style_turns_sparks.append(p["style"] or "???")
#     style_turns_sparks.append(f"{p["num_turns"]} turns")
#     style_turns_sparks.append(f"{p["num_sparks"]} Sparks")

#     def fmt_price(x: int, sign=False):
#         y = round(x / 1000)
#         if sign:
#             return f"{y:+}k"
#         else:
#             return f"{y}k"

#     return f"""
# ```py
# @ {p['meta']['type_alias'] or p['meta']['type']}
# {" • ".join(style_turns_sparks)}
# {fmt_price(p['money']['net'], True)}c (= {fmt_price(p['money']['income'])} - {fmt_price(abs(p['money']['expenses']))})
# {"\n".join([ "# " + eq for eq in p['equips'] ])}
# ```
# """.strip()


async def format_battle_log_preview(url: str):
    resp = await httpx.AsyncClient().get(url)
    d = resp.json()
    p = d["parsed"]

    template = (DATA_DIR / "log_preview_template.html").read_text()
    template = template.replace("%TYPE%", _humanize_battle_type(p["meta"]))
    template = template.replace("%PLAYER%", d["name"])
    template = template.replace(
        "%DATE%", datetime.fromisoformat(d["created_at"]).strftime("%Y-%m-%d")
    )
    template = template.replace(
        "%STYLE%",
        p["combat"]["style"]["primary"]["name"]
        + " + "
        + (p["combat"]["style"].get("secondary") or dict()).get("name", ""),
    )
    template = template.replace("%TURNS%", format(len(p["meta"]["turnIndices"]), ","))
    template = template.replace(
        "%PROFIT%",
        "∞",  # format(round(p["finances"]["profit"]), ",") + "c"
    )
    template = template.replace(
        r"%GROSS%",
        "∞",  #  format(round(p["finances"]["income"]), ",") + "c"
    )

    eqs = []
    for x in p["drops"].values():
        if not x["isEquip"]:
            continue

        eq = x["name"]
        if not any(
            eq.startswith(tier)
            for tier in [
                "Peerl",
                "Legen",
                # "Magn",
            ]
        ):
            continue
        tier = eq.split(" ")[0]
        eq = eq.replace(tier, tier[0] + ".")
        eqs.append(f'<div class="equip">{eq}</div>')
    template = template.replace(r"%EQUIPS%", "\n".join(eqs))

    heals = []
    for key, cls in [
        ("Last Elixir", ""),
        ("Health Elixir", "hp"),
        ("Health Potion", "hp"),
        ("Full-Cure", "hp"),
        ("Cure", "hp"),
        ("Spirit Elixir", "sp"),
        ("Spirit Potion", "sp"),
    ]:
        cat = p["combat"]["spell"].get(key) or p["usage"].get(key)
        if not cat:
            continue
        count = len(cat["events"]["logIdx"])
        heals.append(f'<div class="{cls}">{count:,} {key}s</div>')
    template = template.replace("%HEALS%", "\n".join(heals))
    template = template.replace("%HEIGHT%", f"{round(len(heals), 2) * 0.75}rem")

    preview_file = DATA_DIR / ("preview_" + d["id"] + ".png")
    hti = Html2Image(output_path=str(preview_file.parent))
    hti.screenshot(html_str=template, save_as=preview_file.name)

    im = Image.open(preview_file)
    im = color_crop(im)
    im = _round_corners(im, 16)
    im = im.resize(
        (round(im.size[0]), round(im.size[1])),
        resample=Resampling.LANCZOS,
        reducing_gap=None,
    )
    preview_file.unlink()

    return im


def _humanize_battle_type(meta: dict):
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

    bt = meta["battleType"]
    if not bt:
        return "???"

    match bt["category"]:
        case "Arena":
            name = ARENA_ALIASES.get(str(bt["categoryValue"]))
            if name:
                return name
            else:
                r = meta.get("round", dict()).get("max", "???")
                return f"Arena {r}r"
        case "Tower":
            return f"Tower {bt['categoryValue']}f"
        case _:
            return bt["category"]
