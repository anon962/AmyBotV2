from PIL.Image import Resampling
from bot.lib.preview_cog.thread_preview import _round_corners
from server.utils.http import init_driver
from datetime import datetime
from config.paths import CONFIG_DIR, DATA_DIR
import httpx
from PIL import Image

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
    with init_driver() as driver:
        tab = driver.open_link_in_new_tab("https://asdf")
        tab.evaluate(
            f"""
            document.querySelector('html').innerHTML = `
                {template}
            `
            """
        )
        # Need to patch botasaurus' DictPos.to_viewport() with
        # def to_viewport(self, scale=1):
        #     if isinstance(self._position, list):
        #         pos =  _Position(self._position)
        #         return pos.to_viewport(scale)
        #     else:
        #         return self._position.to_viewport(scale)

        tab.query_selector(".card").save_screenshot(str(preview_file))

    im = Image.open(preview_file)
    im = im.resize(
        (round(im.size[0] / 4), round(im.size[1] / 4)),
        resample=Resampling.BOX,
    )
    # im = _round_corners(im, 16)
    preview_file.unlink()

    return im
