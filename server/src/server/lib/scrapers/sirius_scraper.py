import sqlite3
import copy
import json
import re
import time
from dataclasses import dataclass
from typing import Any, Literal, Optional, Type

from aiohttp import ClientSession
from bs4 import BeautifulSoup, Tag
from yarl import URL

from config import SERVER_LOGGER, paths
from server.lib.db import init_db
from server.utils.http import create_session, do_get, do_post
from server.utils.json_cache import JsonCache
from server.utils.misc import load_toml, split_lst
from server.utils.parse import (
    parse_equip_link,
    parse_post_date,
    price_to_int,
    match_and_subtract,
    get_parenthesized,
)
from server.utils.rate_limit import rate_limit

SERVER_LOGGER = SERVER_LOGGER.bind(tags=["kedama"])

_limit = rate_limit(calls=1, period=5, scope="forums")
do_get = _limit(do_get)
do_post = _limit(do_post)


@dataclass
class _Post:
    author: str
    author_id: int
    time: float
    post_id: int
    post_index: int
    content: list[list["_StrWithHref"]]
    el: Tag  # the entire post
    content_el: Tag  # just the post content


@dataclass
class _ThreadPage:
    posts: list[_Post]
    current_page: int
    last_page: int


class SiriusScraper:
    # number of results EH displays per page in the search
    SEARCH_PAGE_SIZE = 25

    # username on forum
    IGNS = ["SIRIUSs", "CornerCactus", "Noni"]

    # forum id (/index.php?showuser=...)
    UIDS = [352564, 95571, 2977124]

    HTML_CACHE_FILE = JsonCache(paths.CACHE_DIR / "sirius_html.json", default=dict)
    html_cache: dict = HTML_CACHE_FILE.load()

    @classmethod
    async def update(cls) -> None:
        db = init_db()

        auction_urls = await cls._fetch_auction_urls()
        # auction_urls = []
        for url in auction_urls:
            listing_query = db.execute(
                """
                SELECT is_complete
                FROM sirius_auctions
                WHERE id = ?
                """,
                [url.query["showtopic"]],
            ).fetchone()
            listing_query = dict(listing_query) if listing_query else dict()
            allow_cached = listing_query.get("is_complete", False)

            listing, equips, thread = await cls.scan_listing(
                db,
                url,
                allow_cached=allow_cached,
            )

            await cls.scan_sellers(
                db=db,
                showtopic=url.query["showtopic"],
                listing=listing,
                first_page=thread,
                items=equips,
                allow_cached=allow_cached,
            )

            db.commit()

    @classmethod
    async def scan_listing(
        cls,
        db: sqlite3.Connection,
        url: URL,
        allow_cached: bool,
    ) -> tuple[dict, list[dict], _ThreadPage]:
        """Fetch / parse thread then update db"""

        async def main():
            auction_id = url.query["showtopic"]
            page, did_fetch = await cls._fetch(
                url,
                allow_cached=allow_cached,
            )
            if did_fetch:
                with db:
                    db.execute(
                        """
                        UPDATE sirius_auctions
                        SET last_fetch_time = ?
                        WHERE id = ?
                        """,
                        (time.time(), auction_id),
                    )

            thread = cls._parse_thread_page(page)

            # Extract listing data
            title = page.select_one(".maintitle td").text.strip()  # type: ignore
            if m := re.search(r"#(\d+(?:\.\d+)?)", title):
                title_short = m.group(1)
            else:
                title_short = "???"
            listing = dict(
                id=auction_id,
                title=title,
                title_short=title_short,
                start_time=thread.posts[0].time,
                is_complete=time.time() - thread.posts[0].time > 86400 * 5,
                thread=thread,
            )

            # Extract item data
            equips, fails = cls._parse_auction_items(auction_id, thread)

            # Remove old data
            purge(auction_id, listing=True, fails=True, equips=True)

            # Insert new data
            with db:
                db.execute(
                    """
                    INSERT INTO sirius_auctions (
                        id,
                        title_short,
                        title,
                        start_time,
                        is_complete
                    ) VALUES (
                        :id,
                        :title_short,
                        :title,
                        :start_time,
                        :is_complete
                    )
                    """,
                    listing,
                )

                db.executemany(
                    """
                    INSERT INTO sirius_equips (
                        id,
                        id_auction,
                        name,
                        eid,
                        key,
                        is_isekai,
                        level,
                        stats,
                        price,
                        start_bid,
                        buyer
                    ) VALUES (
                        :id,
                        :id_auction,
                        :name,
                        :eid,
                        :key,
                        :is_isekai,
                        :level,
                        :stats,
                        :price,
                        :start_bid,
                        :buyer
                    )
                    """,
                    equips,
                )

            return listing, equips, thread

        def purge(
            id: str,
            listing=False,
            equips=False,
            fails=False,
        ) -> None:
            # fmt: off
            with db:
                if equips: db.execute("DELETE FROM sirius_equips WHERE id_auction = ?",(id,),)
                if listing: db.execute("DELETE FROM sirius_auctions WHERE id = ?",(id,),)
            # fmt: on

        return await main()

    @classmethod
    async def scan_sellers(
        cls,
        db: sqlite3.Connection,
        showtopic: str,
        listing: dict,
        first_page: _ThreadPage,
        items: list[dict],
        allow_cached: bool,
    ) -> dict:
        code_to_seller = {x["id"].lower(): None for x in items}
        ids_denormalized = {x["id"].lower(): x["id"] for x in items}

        page = first_page
        while True:
            for post in page.posts:
                if post.author_id in cls.UIDS:
                    continue

                mentioned = [
                    m.lower().strip()
                    for m in re.findall(r"\[(.*?)\]", post.content_el.get_text())
                ]
                for code in mentioned:
                    # Assume first post to mention item code is seller
                    if code in code_to_seller and not code_to_seller[code]:
                        code_to_seller[code] = dict(
                            name=post.author,
                            uid=post.author_id,
                            post_index=post.post_index,
                        )

            if page.current_page == page.last_page:
                break
            else:
                next_page_st = 20 * page.current_page
                next_page_url = URL(
                    f"https://forums.e-hentai.org/index.php?showtopic={showtopic}&st={next_page_st}"
                )
                next_page_raw, did_fetch = await cls._fetch(
                    next_page_url,
                    allow_cached=allow_cached,
                )
                next_page = cls._parse_thread_page(next_page_raw)

                assert next_page.current_page != page.current_page, (next_page, page)
                page = next_page

        code_to_seller = {ids_denormalized[id]: v for id, v in code_to_seller.items()}

        for id, seller in code_to_seller.items():
            if seller:
                db.execute(
                    """
                    INSERT INTO sirius_equips_seller (
                        id,
                        id_auction,
                        name,
                        uid,
                        post_index
                    ) VALUES (
                        :id, :id_auction, :name, :uid, :post_index
                    )
                    """,
                    dict(
                        id=id,
                        id_auction=listing["id"],
                        name=seller["name"],
                        uid=seller["uid"],
                        post_index=seller["post_index"],
                    ),
                )

        return code_to_seller

    @classmethod
    def _parse_auction_items(
        cls,
        auction_id: str,
        thread: _ThreadPage,
    ) -> tuple[list[dict], list[dict]]:
        """Get items being auctioned

        Returns a dict with the following keys:
            equips:     list[dict] with keys matching db table
            fails:      dict with the following keys: [id, id_auction, summary]
        """

        # The unit suffix for prices (\d+[mkc] ~ 50000c) isn't optional because
        # there are users with purely numbers for their ign
        # and Kedama probably wouldn't write 50000
        # fmt: off
        PRICE_PATT = r'\d+(?:\.?\d+)?[mkc]'
        ITEM_CODE_PATT = re.compile(r"\[([a-z]+)(\d+)\]", re.IGNORECASE)  # [Mat01]
        SUMMARY_PATT = re.compile(r'\(Lv.(\d+|Unassigned)(?:, (.*?))?\)', re.IGNORECASE) # (Lv.406, AVG:123)
        START_BID_PATT = re.compile(rf'\(start:\s*({PRICE_PATT})\)', re.IGNORECASE) # (start: 100m)
        BUYER_PATT = re.compile(rf"current: (.*?) ({PRICE_PATT})", re.IGNORECASE)  # magiclamp 250k #9
        # fmt: on

        def main():
            SERVER_LOGGER.info(f"Parsing auction {auction_id}")

            # Find the first N post(s) with auction items
            item_posts: list[_Post] = []
            for post in thread.posts:
                if post.author_id not in cls.UIDS:
                    break
                item_posts.append(post)
            assert len(item_posts) > 0

            # Filter and parse rows describing an item for sale
            rows: list[list[_StrWithHref]] = []
            for post in item_posts:
                rows.extend(post.content)

            equips = []
            fails = []
            for r in rows:
                text = "".join(str(x) for x in r).strip()
                if m := ITEM_CODE_PATT.match(text):
                    # Handle exceptional lines
                    match parse_quirky_row(auction_id, r):
                        case result, is_mat:
                            equips.append(result)
                            continue
                        case "SKIP":
                            continue
                        case None:
                            pass

                    # Otherwise parse normally
                    try:
                        result = parse_row(auction_id, r)
                        equips.append(result)
                    except Exception:
                        SERVER_LOGGER.exception(f"Failed to parse line: {text}")
                        fails.append(
                            dict(
                                id="".join(m.groups()),
                                id_auction=auction_id,
                                summary=text,
                            )
                        )

            return equips, fails

        def parse_row(auction_id: str, line: list[_StrWithHref]) -> dict:
            urls = [x.href for x in line if x.href]

            ((cat, cat_index), rem) = match_and_subtract(line[0].text, ITEM_CODE_PATT)  # type: ignore
            assert rem.strip() == "", rem
            assert len(line) == 3, line
            assert len(urls) == 1, urls
            result = parse_equip_row(line[1], line[2].text)

            result["id"] = f"{cat}{cat_index}"
            result["id_auction"] = auction_id
            return result

        def parse_equip_row(url: _StrWithHref, text: str) -> dict:
            rem = text
            result: dict[str, Any] = dict(name=url.text)

            # Extract equip eid / key
            [eid, key, is_isekai] = parse_equip_link(url.href)  # type: ignore
            result["eid"] = eid
            result["key"] = key
            result["is_isekai"] = is_isekai

            #  [wd03] Legendary Hallowed Shortsword of Balance (Lv.336, AVG:181) (current: Kagoraphobia 50k)✅
            # grps, rem = get_parenthesized(rem)

            # Extract level and stats
            match match_and_subtract(rem, SUMMARY_PATT):
                case ((level, stats), rem_):
                    if level.lower() == "unassigned":
                        result["level"] = 0
                    else:
                        result["level"] = int(level)

                    result["stats"] = "[]"
                    if stats:
                        result["stats"] = json.dumps(
                            [x.strip() for x in stats.split(",")]
                        )
                    rem = rem_
                case _:
                    raise AssertionError(text)

            # Extract start_bid
            match match_and_subtract(rem, START_BID_PATT):
                case ((start_bid,), rem_):
                    result["start_bid"] = price_to_int(start_bid)
                    rem = rem_
                case _:
                    result["start_bid"] = None

            # Extract buyer
            match match_and_subtract(rem, BUYER_PATT):
                case ((buyer, price), rem_):
                    rem = rem_
                    result["buyer"] = buyer.strip()
                    result["price"] = price_to_int(price)
                case _:
                    result["buyer"] = None
                    result["price"] = None

            rem = rem.strip()
            if len(rem) >= 10:
                SERVER_LOGGER.warning(f"Remainder is [{rem}] from [{text}]")
            elif rem:
                SERVER_LOGGER.trace(f"Remainder is [{rem}] from [{text}]")

            return result

        def parse_quirky_row(
            auction_id: str, line: list[_StrWithHref]
        ) -> tuple[dict, bool] | Literal["SKIP"] | None:
            """Skip certain lots or update the text so that they can be parsed

            This isn't try-catched so verify this actually works and only affects the intended lot
            """

            text = "".join(str(x) for x in line).strip()

            # Hard-coded exceptions
            match auction_id:
                case "9999":
                    pass

        return main()

    @classmethod
    async def _fetch_auction_urls(cls) -> list[URL]:
        """Get list of auctions"""

        async def main():
            session = await cls._create_session()

            # Get first page of search results
            pages = [await fetch_first_page(session)]

            # Get remaining pages
            pages.extend(
                [
                    await do_get(url, session=session, content_type="html")
                    for url in get_other_pages(pages[0])
                ]
            )

            # Extract thread urls
            await session.close()
            auction_urls = extract_thread_urls(pages)
            return auction_urls

        async def fetch_first_page(session: ClientSession) -> BeautifulSoup:
            """Search forum for auction threads and return page 1"""
            # from test.stubs.kedama import TMP_SEARCH; return BeautifulSoup(TMP_SEARCH, 'lxml')  # fmt: skip

            url = URL("https://forums.e-hentai.org/index.php?act=Search&CODE=01")
            data = {
                # "keywords": "DIY Persistent Equipment",
                # "namesearch": cls.SIRIUS_IGN,
                "keywords": "DIY Auction",
                "namesearch": "",
                "forums[]": "77",
                "searchsubs": "1",
                "prune": "0",
                "prune_type": "newer",
                "sort_key": "last_post",
                "sort_order": "desc",
                "search_in": "titles",
                "result_type": "topics",
            }
            soup: BeautifulSoup = await do_post(
                url,
                data=data,
                session=session,
                content_type="html",
            )

            link = soup.select_one(".redirectfoot > a")
            assert link
            href = link["href"]
            assert href

            href_decoded = str(href).replace("&amp;", "&")
            assert "act=Search" in href_decoded, href_decoded
            assert "searchid=" in href_decoded, href_decoded

            page: BeautifulSoup = await do_get(
                href_decoded,
                session=session,
                content_type="html",
            )
            return page

        def get_other_pages(page_one: BeautifulSoup) -> list[URL]:
            """Get url for each page in search results"""

            # Find paginator
            paginator = page_one.select_one(".pagelink")
            if not paginator:
                return []
            paginator = paginator.parent

            # Find url of last page
            last_page_el = paginator.select_one(".pagelinklast > a")  # type: ignore
            if last_page_el is None:
                # If absent, this means all the page links are visible
                page_els = paginator.select(".pagelink > a:not([title='Next page'])")  # type: ignore
                page_urls = [URL(str(a["href"])) for a in page_els]
                return page_urls

            last_page_url = URL(str(last_page_el["href"]))
            assert "st" in last_page_url.query

            # Guess page count based on the &st=## offset of last page
            last_offset = int(last_page_url.query["st"])
            assert last_offset % cls.SEARCH_PAGE_SIZE == 0
            num_pages = 1 + last_offset // cls.SEARCH_PAGE_SIZE

            # Create urls for other pages
            base_url = last_page_url
            urls = [base_url % dict(st=i * 25) for i in range(1, num_pages)]
            return urls

        def extract_thread_urls(pages: list[BeautifulSoup]) -> list[URL]:
            """Grab url for each search result

            Args:
                pages: Search result pages
            """

            auction_urls: list[URL] = []

            for soup in pages:
                title_els = soup.select(
                    # :not([valign]) filters the sticky icon
                    # :not([title]) filters the other icons (paperclip / pagination)
                    ".ipbtable .ipbtable td:not([valign]) > a:not([title])"
                )
                assert len(title_els) == cls.SEARCH_PAGE_SIZE or soup is pages[-1]

                for a in title_els:
                    url = URL(str(a["href"]))

                    thread_id = url.query.get("showtopic")
                    assert thread_id is not None

                    normalized = url.with_query(showtopic=thread_id).with_fragment(None)
                    auction_urls.append(normalized)

            return auction_urls

        return await main()

    @classmethod
    async def _create_session(cls) -> ClientSession:
        secrets = load_toml(paths.SECRETS_FILE).value
        cookies = {k: str(v) for k, v in secrets["EH_COOKIES"].items()}

        session = create_session()
        session.cookie_jar.update_cookies(cookies)
        return session

    @classmethod
    async def _fetch(cls, url: URL, allow_cached: bool) -> BeautifulSoup:
        """Fetch auction thread"""

        key = str(url)

        did_fetch = False
        if not allow_cached or key not in cls.html_cache:
            # Fetch
            did_fetch = True
            html: str = await do_get(url, content_type="text")
            cls.html_cache[key] = html
            cls.HTML_CACHE_FILE.dump(cls.html_cache)

        html = cls.html_cache[key]
        page = BeautifulSoup(html, "lxml")
        return page, did_fetch

    @classmethod
    def _parse_thread_page(cls, soup: BeautifulSoup) -> _ThreadPage:
        """Get posts on forum page"""

        post_els = soup.select(
            "*:not(#topicoptionsjs) > div.borderwrap > table:first-child"
        )
        assert 1 <= len(post_els) <= 20

        posts: list[_Post] = []
        for post_el in post_els:
            trs = post_el.select(":scope > tr")
            assert len(trs) == 3

            [top_el, mid_el, _] = trs

            # Parse top section of post
            date_el = top_el.select_one("td.subtitle > div:first-child > span")
            time = parse_post_date(date_el.text)  # type: ignore

            index_el = top_el.select_one(".postdetails > a[onclick]")
            post_index = re.fullmatch(r"#(\d+)", index_el.text).group(1)  # type: ignore
            post_index = int(post_index)
            post_id = re.search(r"link_to_post\((\d+)\)", index_el["onclick"]).group(1)  # type: ignore
            post_id = int(post_id)

            # Parse middle section of post
            tds = mid_el.select(":scope > td")
            assert tds and len(tds) == 2

            username_el = tds[0].select_one(".postdetails > .bigusername > a")
            author = username_el.text  # type: ignore
            profile_url = URL(str(username_el["href"]))  # type: ignore
            author_id = int(profile_url.query["showuser"])

            content_el = tds[1].select_one(
                ":scope > .postcolor"
            )  # cuts off signature section
            content = [x for x in _PostParser.parse(content_el) if x]  # type: ignore

            posts.append(
                _Post(
                    author=author,
                    author_id=author_id,
                    time=time,
                    post_id=post_id,
                    post_index=post_index,
                    content=content,
                    el=post_el,
                    content_el=content_el,  # type: ignore
                )
            )

        current_page_el = soup.select_one(".pagecurrent")
        if not current_page_el:
            current_page = 1
            last_page = 1
        else:
            current_page = int(current_page_el.text)

            last_page_el = soup.select_one(".pagelinklast:last-of-type a")
            if last_page_el:
                last_page_url = last_page_el["href"]
                last_page_st = int(re.search(r"&st=(\d+)", last_page_url).group(1))  # type: ignore
                last_page = last_page_st / 20
                if not last_page.is_integer():
                    raise Exception(last_page_url)
            else:
                last_page = current_page

        return _ThreadPage(
            posts=posts,
            current_page=current_page,
            last_page=int(last_page),
        )


@dataclass
class _StrWithHref:
    text: str
    href: Optional[str]

    def __str__(self):
        return self.text


class _PostParser:
    class NEWLINE:
        pass  # poor mans singleton

    @classmethod
    def parse(cls, post: Tag) -> list[list[_StrWithHref]]:
        """Split the post content into rows, ideally like it would look in the browser

        We assume post contains only inline elements like <a>, with the exception of <br>
        The returned value describes the text content of each line, while retaining any hrefs
        """

        parts = cls._parse(post)

        # Split by <br>
        rows: list[list[_StrWithHref]] = split_lst(parts, lambda x: x is cls.NEWLINE)

        # Simplify by joining consecutive fragments without an href
        result = []
        for row in rows:
            if len(row) == 0:
                result.append([])
                continue

            buffer = None
            new_row = []
            for frag in row:
                if frag.href:
                    if buffer:
                        new_row.append(buffer)
                        buffer = None
                    new_row.append(frag)
                    continue
                else:
                    if buffer:
                        buffer.text += frag.text
                    else:
                        buffer = copy.deepcopy(frag)

            if buffer:
                new_row.append(buffer)

            result.append(new_row)

        return result

    @classmethod
    def _parse(cls, post: Tag) -> list[_StrWithHref | Type[NEWLINE]]:
        """Get a list of [some_text, some_text, NEWLINE, some_text, NEWLINE, ...]"""

        result = []
        for child in post.children:
            if isinstance(child, Tag):
                if child.name == "br":
                    result.append(cls.NEWLINE)
                elif child.name == "a" and child.get("href"):
                    result.append(
                        _StrWithHref(text=child.text, href=str(child["href"]))
                    )
                else:
                    result.extend(cls._parse(child))
            else:
                result.append(_StrWithHref(text=child.text, href=None))
        return result


if __name__ == "__main__":
    # fmt: off
    import asyncio
    async def main():
        await SiriusScraper.update()
    asyncio.run(main())
