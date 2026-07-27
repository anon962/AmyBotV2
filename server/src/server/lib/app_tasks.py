import orjson
from itertools import batched
import asyncio
from server.lib.battle_logs.parse_log import parse_logs_cached
from config.log import DB_LOG
from server.lib.battle_logs.battle_log_db import BlDb
from server.lib.battle_logs.parse_log import LogParserPool
from server.lib.scrapers.market_scraper import MarketScraper
from server.lib.scrapers.sirius_scraper import SiriusScraper
from server.lib.scrapers.super_scraper import SuperScraper
import asyncio
import datetime
import json

import aiohttp
from bs4 import BeautifulSoup

from config.paths import RANGES_FILE
from server.lib.equip_parser import LOGGER
from server.lib.db import Db, init_db, insert_metadata, select_metadata
from server.utils.html import select_one_or_raise

HV_FETCH_DELAY_SECONDS = 0.5
RANGE_FETCH_DELAY_SECONDS = 86400 * 3
AUCTION_FETCH_DELAY_SECONDS = 86400 * 3
NAME_UPDATE_DELAY = 86400 * 1
PRICE_UPDATE_DELAY = 86400 * 1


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
            db = await BlDb.connect()

            last_fetch = await db.select_col(
                "created_at",
                """
                SELECT created_at
                FROM prices
                ORDER by created_at DESC
                """,
            )

            if last_fetch:
                last_fetch = datetime.datetime.fromisoformat(last_fetch)
                next_fetch = last_fetch + datetime.timedelta(seconds=PRICE_UPDATE_DELAY)
                now = datetime.datetime.now(tz=datetime.timezone.utc)

                if now < next_fetch:
                    delay = (next_fetch - now).seconds
                    LOGGER.info(f"Sleeping for {delay}s before price_update...")
                    await asyncio.sleep(delay)

            data = await MarketScraper.update()
            update = dict(
                created_at=datetime.datetime.now(tz=datetime.timezone.utc).isoformat(),
                data=orjson.dumps(data),
            )
            await db.execute(
                """
                INSERT INTO prices (
                    created_at,
                    data
                ) VALUES (
                    :created_at,
                    :data
                )
                """,
                update,
            )
            await db.commit()

    return poll()


def create_log_parser_task(state):
    async def run():
        while not hasattr(state, "log_parser_pool"):
            await asyncio.sleep(0.5)

        pool: LogParserPool = state.log_parser_pool
        bldb = await BlDb.connect()

        logs_query = await (
            await bldb.execute(
                """
                SELECT id, version
                FROM logs
                WHERE version < ?
                """,
                [BlDb.PARSER_VERSION],
            )
        ).fetchall()
        if len(logs_query) == 0:
            return

        DB_LOG.info(
            f"Migrating {len(logs_query):,} battle logs from v{logs_query[0]['version']} to v{BlDb.PARSER_VERSION}"
        )

        ids = [r["id"] for r in logs_query]
        for batch in batched(ids, 256):
            await parse_logs_cached(
                bldb,
                pool,
                batch,
                None,
                regenerate=True,
            )

        DB_LOG.info(f"Migration done")

    return run()
