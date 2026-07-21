from server.lib.middleware import GZipRequestWare
from server.lib.scrapers.market_scraper import MarketScraper
from server.lib.routes.battle_log import log_router
from server.lib.routes.auction import auction_router
from server.lib.scrapers.sirius_scraper import SiriusScraper
from server.lib.scrapers.super_scraper import SuperScraper
import re
import asyncio
import datetime
import json
import sqlite3
from sqlite3 import Connection
from typing import Optional

import aiohttp
from bs4 import BeautifulSoup
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from config.paths import RANGES_FILE
from server.lib import (
    SERVER_LOGGER,
)
from server.lib.equip_parser import LOGGER
from server.lib.middleware import ErrorLog, GZipWrapper, PerformanceLog, RequestLog
from server.lib.db import Db, init_db, insert_metadata, select_metadata
from server.utils.html import select_one_or_raise
from server.utils.sql import WhereBuilder

HV_FETCH_DELAY_SECONDS = 0.5
RANGE_FETCH_DELAY_SECONDS = 86400 * 3
AUCTION_FETCH_DELAY_SECONDS = 86400 * 3
NAME_UPDATE_DELAY = 86400 * 1
PRICE_UPDATE_DELAY = 86400 * 1

app = FastAPI()
app.include_router(auction_router)
app.include_router(log_router)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Endpoints with a gzip'd response
GZipWrapper.endpoints = [
    "/export/sqlite",
    "/export/json",
    re.compile("/battle_logs/.+"),
    re.compile("/logs/.*.js"),
    re.compile("/search_logs"),
]

# Order matters, topmost are called first
app.add_middleware(ErrorLog)
app.add_middleware(GZipWrapper)
app.add_middleware(PerformanceLog)
app.add_middleware(RequestLog)
app.add_middleware(GZipRequestWare)

EXPORTED_TABLES = ['super_auctions', 'super_equips', 'super_mats', 'super_fails', 'kedama_auctions' ,'kedama_equips', 'kedama_mats', 'kedama_fails_item', 'lottery_weapon', 'lottery_armor', 'equips']  # fmt: skip


@app.get("/lottery/search")
def get_lottery(
    equip: Optional[str] = None,
    user: Optional[str] = None,
    user_partial: Optional[str] = None,
    min_date: Optional[float] = None,
    max_date: Optional[float] = None,
    db: Connection = Depends(init_db),
):
    """Search lottery data

    The equip name and user name can be a comma separated list (eg "peerl,oak,heimd" instead of "Peerless Oak Staff of Heimdall")
    """
    where_builder = WhereBuilder("AND")

    # Filter by item name
    if equip is not None:
        fragments = [x.strip() for x in equip.split(",")]
        for fragment in fragments:
            where_builder.add('"1_prize" LIKE ?', f"%{fragment}%")

    # Create date filters (utc)
    if min_date is not None and max_date is not None and max_date < min_date:
        raise HTTPException(
            400, detail=f"min_date > max_date ({min_date} > {max_date})"
        )
    if min_date is not None:
        where_builder.add("date >= ?", min_date)
    if max_date is not None:
        where_builder.add("date <= ?", max_date)

    # Filter by winner name
    user_cols = ["1_user", "1b_user", "2_user", "3_user", "4_user", "5_user"]
    if user is not None:
        wb = WhereBuilder("OR")
        for col in user_cols:
            wb.add(f'"{col}" = ?', user)
        where_builder.add_builder(wb)
    elif user_partial is not None:
        wb = WhereBuilder("OR")
        for col in user_cols:
            wb2 = WhereBuilder("AND")
            fragments = [x.strip() for x in user_partial.split(",")]
            for fragment in fragments:
                wb2.add(f'"{col}" LIKE ?', f"%{fragment}%")
            wb.add_builder(wb2)
        where_builder.add_builder(wb)

    # Run query
    rows = []
    with db:
        for type in ["weapon", "armor"]:
            where, query_data = where_builder.print()
            query = f"""
                SELECT * FROM lottery_{type}
                {where}
                """
            SERVER_LOGGER.trace(f"Search lottery {query} {query_data}")
            rs = db.execute(query, query_data).fetchall()
            for r in rs:
                data = dict(r)
                data["type"] = type
                rows.append(data)

    # Recombine columns into list of (item, winner)
    parse = json.loads

    result = []
    for r in rows:
        result.append(
            dict(
                date=r["date"],
                tickets=r["tickets"],
                lottery=dict(id=r["id"], type=r["type"]),
                prizes=[
                    [r["1_prize"], r["1_user"]],
                    [r["1b_prize"], r["1b_user"]],
                    [parse(r["2_prize"]), r["2_user"]],
                    [parse(r["3_prize"]), r["3_user"]],
                    [parse(r["4_prize"]), r["4_user"]],
                    [parse(r["5_prize"]), r["5_user"]],
                ],
            ),
        )

    return result


@app.get("/export/sqlite", response_class=PlainTextResponse)
def export_sqlite(db: Connection = Depends(init_db)):
    """Equivalent to .dump in sqlite3"""

    db_copy = sqlite3.connect(":memory:")
    db.backup(db_copy)

    with db_copy:
        # Delete unnecessary tables
        tables = db_copy.execute(
            'SELECT name FROM sqlite_master WHERE type = "table"'
        ).fetchall()
        tables = [x[0] for x in tables]

        for tbl in tables:
            if tbl not in EXPORTED_TABLES:
                db_copy.execute(f"DROP TABLE {tbl}")

    # Export
    resp = "\n".join(db_copy.iterdump())
    return resp


@app.get("/export/json")
def export_json(db: Connection = Depends(init_db)):
    """Dump DB as JSON"""
    resp = dict()

    with db:
        for tbl in EXPORTED_TABLES:
            resp[tbl] = [dict(x) for x in db.execute(f"SELECT * FROM {tbl}").fetchall()]

    return resp


db_lock = asyncio.Lock()


def create_range_update_task():
    async def poll_ranges():
        while True:
            db = init_db()

            delay = 0
            last_fetch = select_metadata(db, "last_range_update")

            if last_fetch:
                last_fetch = datetime.datetime.fromisoformat(last_fetch)
                next_fetch = last_fetch + datetime.timedelta(
                    seconds=RANGE_FETCH_DELAY_SECONDS
                )
                now = datetime.datetime.now()

                if now < next_fetch:
                    delay = (next_fetch - now).seconds
                    LOGGER.info(f"Sleeping for {delay}s before range fetch...")
                    await asyncio.sleep(delay)

            now = datetime.datetime.now()
            insert_metadata(db, "last_range_update", now.isoformat())
            db.commit()

            LOGGER.info("Fetching ranges...")
            async with aiohttp.ClientSession() as session:
                resp = await session.get("https://reasoningtheory.net/viewranges")
                html = await resp.text()

            if resp.status != 200:
                LOGGER.error(f"Range update failed with {resp.status}")

            soup = BeautifulSoup(html, "lxml")
            script_el = select_one_or_raise(soup, "[data-itemranges]")

            data = json.loads(script_el["data-itemranges"])  # type: ignore
            RANGES_FILE.write_text(json.dumps(data))
            LOGGER.info("Range update complete")

    return poll_ranges()


def create_scan_auction_task():
    async def poll():
        while True:
            db = init_db()

            last_fetch = select_metadata(db, "last_auction_update")

            if last_fetch:
                last_fetch = datetime.datetime.fromisoformat(last_fetch)
                next_fetch = last_fetch + datetime.timedelta(
                    seconds=AUCTION_FETCH_DELAY_SECONDS
                )
                now = datetime.datetime.now()

                if now < next_fetch:
                    delay = (next_fetch - now).seconds
                    LOGGER.info(f"Sleeping for {delay}s before auction scan...")
                    await asyncio.sleep(delay)

            now = datetime.datetime.now()
            insert_metadata(db, "last_auction_update", now.isoformat())
            db.commit()

            await SuperScraper.update()
            await SiriusScraper.update()

    return poll()


def create_name_dictionary_task():
    async def poll_ranges():
        while True:
            db = init_db()

            delay = 0
            last_update = select_metadata(db, "last_name_update")

            # Calculate next update
            if last_update:
                last_update = datetime.datetime.fromisoformat(last_update)
                next_fetch = last_update + datetime.timedelta(seconds=NAME_UPDATE_DELAY)
                now = datetime.datetime.now()

                if now < next_fetch:
                    delay = (next_fetch - now).seconds
                    LOGGER.info(f"Sleeping for {delay}s before name update...")
                    await asyncio.sleep(delay)

            # Log update time
            now = datetime.datetime.now()
            insert_metadata(db, "last_name_update", now.isoformat())
            db.commit()

            # Run update
            LOGGER.info("Updating equip name dictionary...")
            words = tally_words(db)

            db.execute("DELETE FROM equip_words")
            for word, count in words.items():
                db.execute(
                    """
                    INSERT INTO equip_words (
                        word, count
                    ) VALUES (
                        ?, ?
                    )
                    """,
                    [word, count],
                )
            db.commit()
            LOGGER.info("Dictionary update complete")

    def tally_words(db: Db):
        rs: list[dict[str, str]] = db.execute(
            """
            SELECT json_extract(data, '$.name') name
            FROM equips
            """
        ).fetchall()

        all_words = dict()
        for r in rs:
            words = r["name"].split()
            for w in words:
                all_words.setdefault(w, 0)
                all_words[w] += 1

        return all_words

    return poll_ranges()


def create_price_update_task():
    async def poll():
        while True:
            db = init_db()

            last_fetch = select_metadata(db, "last_price_update")

            if last_fetch:
                last_fetch = datetime.datetime.fromisoformat(last_fetch)
                next_fetch = last_fetch + datetime.timedelta(seconds=PRICE_UPDATE_DELAY)
                now = datetime.datetime.now()

                if now < next_fetch:
                    delay = (next_fetch - now).seconds
                    LOGGER.info(f"Sleeping for {delay}s before price_update...")
                    await asyncio.sleep(delay)

            now = datetime.datetime.now()
            insert_metadata(db, "last_price_update", now.isoformat())
            db.commit()

            await MarketScraper.update()

    return poll()
