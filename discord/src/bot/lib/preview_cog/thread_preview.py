import traceback
import base64
import io
from pathlib import Path
from uuid import uuid4
import datetime
import re
from typing import Any, Literal

import aiohttp
import bs4
import loguru
import tomli
import yarl
from bs4 import BeautifulSoup, Tag

from PIL import Image, ImageDraw
from config import paths
from config.paths import CONFIG_DIR, DATA_DIR, PFP_DIR
from bot.lib import types
from bot.lib.equip_cog import fetch_equips
from bot.lib.table import Col, Table
from server.lib.scrapers.super_scraper import SuperScraper
from server.utils.html import (
    ensure,
    get_attr_or_raise,
    get_self_text,
    get_stripped_text,
    get_tag,
    search_or_raise,
    select_one_or_raise,
)
from server.utils.http import emulate_browser_request, init_driver
from server.utils.misc import download_image
from server.utils.discord import truncate, truncate_lines

LOGGER = loguru.logger.bind(tags=["discord_bot"])


def extract_thread_links(text: str) -> list[dict]:
    m_urls: list[tuple[str | None, str]] = re.findall(
        r"(!?)([^\s]+forums\.e-hentai\.org[^\s]*)", text
    )

    threads = []
    for prefix, url_text in m_urls:
        try:
            url = yarl.URL(url_text)
        except Exception:
            continue

        # Thread id
        tid = url.query.get("showtopic")
        if tid is None:
            continue
        try:
            tid = int(tid)
        except ValueError:
            continue

        # Post index
        st = url.query.get("st")
        if st is not None:
            try:
                st = int(st)
            except ValueError:
                continue

        # Post id
        pid = url.query.get("p")
        if pid is not None:
            try:
                pid = int(pid)
            except ValueError:
                continue

        view = url.query.get("view")
        find_post = view and view == "findpost"

        threads.append(
            dict(
                tid=tid,
                st=st,
                pid=pid,
                find_post=find_post,
                is_expanded=bool(prefix),
            )
        )

    return threads


def format_thread_preview(
    thread: dict,
    auction_info: list[types._Equip.CogEquip] | None,
    is_expanded: bool,
    target_pid: int | None = None,
    is_miniature=False,
):
    config = tomli.loads((CONFIG_DIR / "preview_config.toml").read_text())
    target: dict | None = find_target_post(thread, target_pid)
    if not target:
        target = dict(
            index=thread["posts"][0]["index"],
            post=thread["posts"][0],
        )

    length_mult = config["expansion_multiplier"] if is_expanded else 1
    if is_miniature:
        length_mult /= 3
    if auction_info:
        length_mult /= 2

    title = truncate(
        thread["title"],
        config["max_title_length"],
    )

    sub_title = thread["description"]
    post_body = target["post"]["body_text"]  # .replace("\n\n", "\n")
    post_body = truncate_lines(
        post_body,
        config["max_body_length_lines"] * length_mult,
        "...\n\n[...]",
    )
    post_body = truncate(
        post_body,
        length_mult * config["max_body_length"],
        "...\n\n[...]",
    )
    post_body = post_body or "(This space intentionally left blank)"

    # by qw3rty67 | 2018-01-15 | The HentaiVerse Chat
    author = target["post"]["author"]
    author_url = f'https://forums.e-hentai.org/index.php?showuser={author["uid"]}'

    author_emoji = ""
    if auction_info:
        author_emoji = "<:super:1343214468561244270>"

    if auction_info:
        footer = f"by {author_emoji} [{author['name']}]({author_url})"
        footer_raw = f"by {author_emoji} {author['name']}"
    else:
        footer = f"by [{author['name']}]({author_url})"
        footer_raw = f"by {author['name']}"

    footer = f'#{target["post"]["index"] + 1} ' + footer
    footer_raw = f'#{target["post"]["index"] + 1} ' + footer_raw

    date = target["post"]["date"]
    footer += " | " + date.strftime(r"%Y-%m-%d")
    footer_raw += " | " + date.strftime(r"%Y-%m-%d")

    forum_name = truncate(thread["forum"]["name"], 25)
    footer += f" | [{forum_name}]({thread['forum']['href']})"
    footer_raw += f" | {forum_name}"

    auction_body = ""
    if auction_info:
        auction_body = format_auction_info(auction_info)
        auction_body = f"```ts\n\n{auction_body}\n```"

    parts = dict(
        title=title,
        sub_title=sub_title,
        body=post_body,
        auction_body=auction_body,
        footer=footer,
        footer_raw=footer_raw,
    )
    meta = dict(
        target=target,
        author=author,
    )

    return (
        parts,
        meta,
    )


async def fetch_thread(
    tid: int,
    index_start: int | None,
    pid: int | None,
    find_post=False,
) -> tuple[BeautifulSoup, str] | None:
    url = yarl.URL("https://forums.e-hentai.org/index.php")

    query = dict(showtopic=str(tid))
    if index_start is not None:
        query["st"] = str(index_start)
    if pid is not None:
        query["p"] = str(pid)
    if find_post:
        query["view"] = "findpost"

    url = url.with_query(query)

    async with aiohttp.ClientSession() as session:
        LOGGER.info(f"Fetching {url}")
        resp = await session.get(url)
        LOGGER.info(f"{resp.status} for {url}")

        html = await resp.text(errors="ignore")

    if resp.status == 403:
        LOGGER.info(f"Fetching (via browser) {url}")
        html = await emulate_browser_request(url=str(url))

    if not html:
        return None

    return BeautifulSoup(html, "lxml"), str(url)


PFP_EXTS = ["png", "jpg", "jpeg", "gif"]


async def fetch_user_thumbnail(
    uid: int,
    from_cache: bool | Literal["auto"] = False,
) -> dict | None:
    candidates = [f"av-{uid}.{ext}" for ext in PFP_EXTS]

    if from_cache == True or from_cache == "auto":
        for filename in candidates:
            url = "https://forums.e-hentai.org/uploads/" + filename
            fp = PFP_DIR / filename
            if fp.exists():
                im = Image.open(fp)
                return dict(
                    im=im,
                    url=url,
                    color=_get_highlight_color(im),
                )
        else:
            if from_cache == True:
                return None

    for filename in candidates:
        url = "https://forums.e-hentai.org/uploads/" + filename

        try:
            print("Fetching thumbnail", url)
            im = await download_image(url)
            im.save(PFP_DIR / filename)
            return dict(
                im=im,
                url=url,
                color=_get_highlight_color(im),
            )
        except (ValueError, FileNotFoundError):
            continue

    return None


# slop
def _get_highlight_color(im: Image.Image) -> tuple[int, int, int]:
    import colorsys
    import numpy as np

    n_colors = 16
    q = im.convert("RGB").quantize(colors=n_colors, kmeans=4)
    palette = q.getpalette()[: n_colors * 3]
    colors = [tuple(palette[i * 3 : i * 3 + 3]) for i in range(n_colors)]

    counts = np.bincount(np.array(q).flatten(), minlength=n_colors)[:n_colors]

    def score(i):
        _, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in colors[i]))
        return s * counts[i]

    return colors[max(range(n_colors), key=score)]

    def saturation(rgb):
        _, s, _ = colorsys.rgb_to_hsv(*(x / 255 for x in rgb))
        return s

    return max(colors, key=saturation)


def parse_thread(soup: BeautifulSoup) -> dict:
    title_desc_el = ensure(soup.select_one(".ipbtable + .borderwrap .maintitle div"))
    title = get_stripped_text(ensure(title_desc_el.select_one("b")))
    description = get_self_text(title_desc_el).strip(", ")

    forum_el = ensure(soup.select_one("#navstrip > a:last-child"))
    forum_name = get_stripped_text(forum_el)
    forum_href = get_attr_or_raise(forum_el, "href")

    post_els = soup.select("div:not(#topicoptionsjs) > .borderwrap > table")
    posts = [_parse_post(el) for el in post_els]

    return dict(
        title=title,
        description=description,
        posts=posts,
        forum=dict(
            name=forum_name,
            href=forum_href,
        ),
    )


def _parse_post(post_el: Tag) -> dict:
    date_el = ensure(post_el.select_one(".subtitle span"))
    date_text = get_stripped_text(date_el)
    date = _parse_date(date_text)

    author_el = ensure(post_el.select_one(".bigusername > a"))
    author_name = get_stripped_text(author_el)
    author_url = yarl.URL(get_attr_or_raise(author_el, "href"))
    author_id = int(author_url.query.getone("showuser"))

    body_el = ensure(post_el.select_one(".postcolor"))
    body_parts = _parse_body(body_el)
    body_text = ""
    img_urls = []
    for p in body_parts:
        if p.get("text"):
            body_text += p["text"]
        elif p.get("img"):
            img_urls.append(p["img"])
    body_text = re.sub(r" +", " ", body_text)
    body_text = re.sub(r"\n\n+", "\n\n", body_text, flags=re.MULTILINE)
    body_text = re.sub(r"\(IMG:.*?\)", "", body_text)
    body_text = body_text.strip()

    post_index_el = select_one_or_raise(post_el, ".postdetails > a")
    post_index = -1 + int(
        search_or_raise(
            r"#(\d+)",
            get_stripped_text(post_index_el),
        ).group(1)
    )
    post_id = int(
        search_or_raise(
            r"link_to_post\((\d+)\)",
            get_attr_or_raise(post_index_el, "onclick"),
        ).group(1)
    )

    return dict(
        pid=post_id,
        index=post_index,
        date=date,
        author=dict(
            name=author_name,
            uid=author_id,
        ),
        body_text=body_text,
        img_urls=img_urls,
    )


def _parse_body(el: bs4.Tag):
    parts = []

    if isinstance(el, bs4.Tag):
        if get_tag(el) in ["div", "br"]:
            parts.append(dict(text="\n"))
        elif get_tag(el) in ["li"]:
            parts.append(dict(text="\n- "))

    children = el.children
    if isinstance(children, (bs4.element.NavigableString, str)):
        parts.append([dict(text=children.text)])
        return parts

    for child_el in children:
        child_el = ensure(child_el, bs4.Tag | bs4.element.NavigableString)
        attrs = getattr(child_el, "attrs", dict())
        classes = attrs.get("class", [])

        if isinstance(child_el, bs4.element.NavigableString):
            parts.append(dict(text=child_el.text))
        elif "quotetop" in classes:
            parts.append(dict(text="[quote]...[/quote]"))
        elif "quotemain" in classes:
            pass
        elif "edit" in classes:
            pass
        elif (child_el.name.lower()) == "img":
            if src := attrs.get("src"):
                parts.append(dict(img=src))
        elif (child_el.name.lower()) == "a":
            parts.append(dict(text=child_el.text))

            if any(
                attrs.get("href", "").lower().endswith(ext) for ext in [".png", ".jpg"]
            ):
                parts.append(dict(img=attrs["href"]))
            elif "act=Attach" in attrs.get("href", ""):
                parts.append(dict(img=attrs["href"]))
        else:
            parts.extend(_parse_body(child_el))

    return parts


def _parse_date(date_text: str):
    MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

    if date_text.startswith("Today"):
        # Today, 12:58
        hr, min = search_or_raise(r"Today, (\d+):(\d+)", date_text).groups()
        date = datetime.datetime.today().replace(hour=int(hr), minute=int(min))
    elif date_text.startswith("Yesterday"):
        # Yesterday, 23:17
        hr, min = search_or_raise(r"Yesterday, (\d+):(\d+)", date_text).groups()
        date = datetime.datetime.today().replace(hour=int(hr), minute=int(min))
        try:
            date = date.replace(day=date.day - 1)
        except Exception:
            traceback.print_exc()
    else:
        # Jul 27 2020, 12:06
        month, day, year, hr, min = search_or_raise(
            r"(\w+) (\d+) (\d+), (\d+):(\d+)", date_text
        ).groups()

        date = datetime.datetime(
            year=int(year),
            month=1 + MONTHS.index(month),
            day=int(day),
            hour=int(hr),
            minute=int(min),
        )

    return date


def find_target_post(thread: dict, pid: int | None) -> dict[str, Any] | None:
    posts_by_pid: dict = {
        p["pid"]: dict(page_index=idx, post=p) for idx, p in enumerate(thread["posts"])
    }
    target_post = posts_by_pid.get(pid, None)
    return target_post


# @todo: accessing server db from bot is gross
async def fetch_super_auction_info(api_url: yarl.URL, id_auction: str):
    if not paths.DB_FILE.exists():
        return

    await SuperScraper.refresh_list()
    await SuperScraper.update()

    params = types._Equip.FetchParams()
    params["id_auction"] = id_auction
    params["is_incomplete"] = True
    equips = await fetch_equips(api_url, params)

    return equips


def format_auction_info(equips: list[types._Equip.CogEquip]) -> str:
    cats: list[dict] = [
        dict(prefix="One", name="1H", num_leg=0, num_peerl=0, num_other=0),
        dict(prefix="Two", name="2H", num_leg=0, num_peerl=0, num_other=0),
        dict(prefix="Sta", name="Staff", num_leg=0, num_peerl=0, num_other=0),
        dict(prefix="Shd", name="Shield", num_leg=0, num_peerl=0, num_other=0),
        dict(prefix="Clo", name="Cloth", num_leg=0, num_peerl=0, num_other=0),
        dict(prefix="Lig", name="Light", num_leg=0, num_peerl=0, num_other=0),
        dict(prefix="Hea", name="Heavy", num_leg=0, num_peerl=0, num_other=0),
    ]

    total_cat: dict = dict(name="Total", num_leg=0, num_peerl=0, num_other=0)

    for eq in equips:
        for cat in cats:
            if eq["id"].startswith(cat["prefix"]):
                key = None
                if eq["name"].startswith("Peerless"):
                    key = "num_peerl"
                elif eq["name"].startswith("Legendary"):
                    key = "num_leg"
                else:
                    key = "num_other"

                cat[key] += 1
                total_cat[key] += 1

                break

    tbl = Table(draw_col_trailers=True)
    tbl.add_col(
        Col("", trailer="Total"),
        [cat["name"] for cat in cats],
    )
    tbl.add_col(
        Col("Peerl.", align="right", trailer=str(total_cat["num_peerl"])),
        [str(cat["num_peerl"]) if cat["num_peerl"] else "-" for cat in cats],
    )
    tbl.add_col(
        Col("Leg.", align="right", trailer=str(total_cat["num_leg"])),
        [str(cat["num_leg"]) if cat["num_leg"] else "-" for cat in cats],
    )
    tbl.add_col(
        Col("Other", align="right", trailer=str(total_cat["num_other"])),
        [str(cat["num_other"]) if cat["num_other"] else "-" for cat in cats],
    )

    return tbl.print()


def generate_thread_render(
    thread: dict,
    is_expanded: bool,
    target_pid: int,
    is_miniature: bool,
    thumbnail: Image.Image | None,
    bg: Image.Image,
):
    parts, meta = format_thread_preview(
        thread,
        None,
        is_expanded,
        target_pid=target_pid,
        is_miniature=is_miniature,
    )

    thumbnail_resolved = thumbnail or Image.open(CONFIG_DIR / "thread_pfp_default.png")

    template = (CONFIG_DIR / "thread_preview_template.html").read_text()
    template = template.replace("__BG__", image_to_base64(bg))
    template = template.replace("__AVATAR__", image_to_base64(thumbnail_resolved))
    template = template.replace("__NAME__", meta["author"]["name"])
    template = template.replace("__INDEX__", str(meta["target"]["post"]["index"] + 1))
    template = template.replace("__CONTENT__", parts["body"].replace("\n", "<br/>"))
    template = template.replace("`", r"\`")

    preview_file = DATA_DIR / ("preview_" + uuid4().hex + ".png")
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

    im = _round_corners(Image.open(preview_file), 16)
    preview_file.unlink()

    return parts["title"], im, parts["footer_raw"]


def _round_corners(image: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", image.size, 0)
    draw = ImageDraw.Draw(mask)

    draw.rounded_rectangle([(0, 0), image.size], radius=radius, fill=255)

    output = image.convert("RGBA")
    output.putalpha(mask)
    return output


def image_to_base64(image: Image.Image, format: str = "PNG") -> str:
    buffered = io.BytesIO()
    image.save(buffered, format=format)
    b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")
    mime = f"image/{format.lower()}"
    return f"data:{mime};base64,{b64}"
