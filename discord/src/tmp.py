from PIL.Image import Resampling
from server.utils.discord import color_crop
from pathlib import Path
import httpx
from datetime import datetime
from config.paths import DATA_DIR
from html2image import Html2Image
from PIL import Image, ImageChops
import asyncio


async def main():
    await format_battle_log_preview(
        "https://hvdata.gisadan.dev/battle_logs/120ad111be854cbdbb403c615d9f0a16"
    )


async def format_battle_log_preview(url: str):
    resp = await httpx.AsyncClient().get(url)
    d = resp.json()
    p = d["parsed"]

    template = (DATA_DIR / "log_preview_template.html").read_text()
    template = template.replace("%TYPE%", p["meta"]["type_alias"] or p["meta"]["type"])
    template = template.replace("%PLAYER%", d["name"])
    template = template.replace(
        "%DATE%", datetime.fromisoformat(d["created_at"]).strftime("%Y-%m-%d")
    )
    template = template.replace("%STYLE%", p["style"] or "???")
    template = template.replace("%TURNS%", format(p["num_turns"], ","))
    template = template.replace("%PROFIT%", format(round(p["money"]["net"]), ",") + "c")
    template = template.replace(
        "%GROSS%", format(round(p["money"]["income"]), ",") + "c"
    )

    heals = []
    for key, cls in [
        ("Last Elixir", ""),
        ("HP Elixir", "hp"),
        ("HP Potion", "hp"),
        ("Full-Cure", "hp"),
        ("Cure", "hp"),
        ("SP Elixir", "sp"),
        ("SP Potion", "sp"),
    ]:
        count = p["casts"].get(key, 0) or p["items"].get(key, 0)
        if not count:
            continue
        heals.append(f'<div class="{cls}">{count:,} {key}s</div>')
    template = template.replace("%HEALS%", "\n".join(heals))
    template = template.replace("%HEIGHT%", f"{round(len(heals), 2) * 0.75}rem")

    preview_file = DATA_DIR / ("preview_" + d["id"] + ".png")
    hti = Html2Image(output_path=str(preview_file.parent))
    hti.screenshot(html_str=template, save_as=preview_file.name)
    hti.browser.print_command = True

    im = Image.open(preview_file)
    im = color_crop(im)
    print(im.mode, im.size)
    im.putalpha(255)
    im.save(preview_file)
    im = im.resize(
        (round(im.size[0] / 4), round(im.size[1] / 4)),
        resample=Resampling.LANCZOS,
        # reducing_gap=None,
    )
    # im = _round_corners(im, 16)
    im.save(preview_file.parent / "a.png")
    # preview_file.unlink()

    return im


asyncio.run(main())
