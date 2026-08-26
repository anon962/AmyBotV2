import asyncio
from server.utils.discord import color_crop
from PIL.Image import Resampling
from bot.lib.preview_cog.thread_preview import _round_corners
from datetime import datetime
from config.paths import DATA_DIR
import httpx
from PIL import Image
from html2image import Html2Image


async def format_battle_log_preview(id: str):
    url = "https://hvdata.gisadan.dev/api/battle_logs/" + id + "?search=1&details=1"
    resp = await httpx.AsyncClient().get(url)
    d = resp.json()
    search = d["parsed"]["search"]
    details = d["parsed"]["details"]

    bt = _humanize_battle_type(search["meta"])
    name = d["name"]
    template = (DATA_DIR / "log_preview_template.html").read_text()
    template = template.replace("%TYPE%", bt)
    template = template.replace("%PLAYER%", name)
    template = template.replace(
        "%DATE%", datetime.fromisoformat(d["created_at"]).strftime("%Y-%m-%d")
    )

    style = "???"
    if sp := search["style"].get("primary"):
        style = _humanize_fighting_style(sp["id"])
        if ss := search["style"].get("secondary"):
            style += " + " + _humanize_fighting_style(ss["id"])
    template = template.replace("%STYLE%", style)

    template = template.replace("%TURNS%", format(search["meta"]["turnCount"], ","))
    template = template.replace(
        "%PROFIT%", format(round(search["finances"]["profit"]), ",") + "c"
    )
    template = template.replace(
        r"%GROSS%", format(round(search["finances"]["income"]), ",") + "c"
    )

    eqs = []
    for eq in search["equips"]:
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
        cat = details["usage"].get(key) or details["combat"]["heal"].get(key)
        if not cat:
            continue
        count = len(cat["events"]["logIdx"])
        heals.append(f'<div class="{cls}">{count:,} {key}s</div>')
    template = template.replace("%HEALS%", "\n".join(heals))
    template = template.replace("%HEIGHT%", f"{round(len(heals), 2) * 0.75}rem")

    preview_file = DATA_DIR / ("preview_" + d["id"] + ".png")
    hti = Html2Image(output_path=str(preview_file.parent))
    hti.browser._subprocess_run_kwargs["timeout"] = 1
    hti.browser.flags.append("--password-store=basic")
    await asyncio.get_running_loop().run_in_executor(
        executor=None,
        func=lambda: hti.screenshot(html_str=template, save_as=preview_file.name),
    )

    im = Image.open(preview_file)
    im = color_crop(im)
    im = _round_corners(im, 16)
    im = im.resize(
        (round(im.size[0]), round(im.size[1])),
        resample=Resampling.LANCZOS,
        reducing_gap=None,
    )
    preview_file.unlink()

    return im, dict(
        bt=bt,
        name=name,
        turns=format(search["meta"]["turnCount"], ","),
        profit=format(round(search["finances"]["profit"]), ",") + "c",
        style=style,
        date=datetime.fromisoformat(d["created_at"]).strftime("%Y-%m-%d"),
    )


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


def _humanize_fighting_style(id: str):
    names = {
        "Dark Mage": {
            "long": "Dark Mage",
            "short": "Dark",
        },
        "Holy Mage": {
            "long": "Holy Mage",
            "short": "Holy",
        },
        "Wind Mage": {
            "long": "Wind Mage",
            "short": "Wind",
        },
        "Elec Mage": {
            "long": "Elec Mage",
            "short": "Elec",
        },
        "Fire Mage": {
            "long": "Fire Mage",
            "short": "Fire",
        },
        "Cold Mage": {
            "long": "Cold Mage",
            "short": "Cold",
        },
        "One-Handed": {
            "long": "One-Handed",
            "short": "1H",
        },
        "Dual Wield": {
            "long": "Dual Wield",
            "short": "DW",
        },
        "Two-Handed": {
            "long": "Two-Handed",
            "short": "2H",
        },
        "Niten": {
            "long": "Niten",
            "short": "Niten",
        },
        "Bonk": {
            "long": "Bonk",
            "short": "Bonk",
        },
    }
    return names.get(id, dict(short=""))["short"]
