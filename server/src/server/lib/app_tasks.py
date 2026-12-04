from server.lib.battle_logs.parse_log import select_log_text
from myutils import throttle
from myutils import rate_limit
import itertools
from server.lib.scrapers.lottery_scraper import LotteryScraper
import datetime
from datetime import timedelta
from myutils import utcnow
from typing import Literal
import json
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

import httpx
import aiohttp
from bs4 import BeautifulSoup

from config.paths import RANGES_FILE
from server.lib.equip_parser import LOGGER
from server.lib.db import Db, init_db, insert_metadata, select_metadata
from server.utils.html import select_one_or_raise

HV_FETCH_DELAY_SECONDS = 0.5
RANGE_FETCH_DELAY_SECONDS = 86400 * 3
AUCTION_FETCH_DELAY_SECONDS = 86400 * 3
LOTTERY_DELAY_SECONDS = 86400 * 0.5
NAME_UPDATE_DELAY = 86400 * 1
PRICE_UPDATE_DELAY = 86400 * 1
MONLAB_UPDATE_DELAY = 86400 * 1


def create_range_update_task(
    loop: asyncio.EventLoop,
):
    async def poll():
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

    return loop.create_task(poll())


def create_scan_auction_task(
    loop: asyncio.EventLoop,
):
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

            # await SuperScraper.update()
            await SiriusScraper.update()

    return loop.create_task(poll())


def create_lottery_task(
    loop: asyncio.EventLoop,
):
    async def poll():
        while True:
            db = init_db()

            last_fetch = select_metadata(db, "last_lottery_update")

            if last_fetch:
                last_fetch = datetime.datetime.fromisoformat(last_fetch)
                next_fetch = last_fetch + datetime.timedelta(
                    seconds=LOTTERY_DELAY_SECONDS
                )
                now = datetime.datetime.now()

                if now < next_fetch:
                    delay = (next_fetch - now).seconds
                    LOGGER.info(f"Sleeping for {delay}s before lottery scan...")
                    await asyncio.sleep(delay)

            done = await LotteryScraper.update()
            if done:
                now = datetime.datetime.now()
                insert_metadata(db, "last_lottery_update", now.isoformat())
                db.commit()
            else:
                await asyncio.sleep(300)

    return loop.create_task(poll())


def create_name_dictionary_task(
    loop: asyncio.EventLoop,
):
    async def poll():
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

    return loop.create_task(poll())


def create_price_update_task(
    loop: asyncio.EventLoop,
):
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
                dict(
                    created_at=datetime.datetime.now(
                        tz=datetime.timezone.utc
                    ).isoformat(),
                    data=orjson.dumps(data["p"]),
                ),
            )
            await db.execute(
                """
                INSERT INTO prices_isekai (
                    created_at,
                    data
                ) VALUES (
                    :created_at,
                    :data
                )
                """,
                dict(
                    created_at=datetime.datetime.now(
                        tz=datetime.timezone.utc
                    ).isoformat(),
                    data=orjson.dumps(data["i"]),
                ),
            )
            await db.commit()

    return loop.create_task(poll())


def create_monlab_update_task(
    loop: asyncio.EventLoop,
):
    client = httpx.AsyncClient()

    async def poll():
        while True:
            db = await BlDb.connect()

            last_fetch = await db.select_col(
                "created_at",
                """
                SELECT created_at
                FROM monlab
                ORDER by created_at DESC
                """,
            )

            if last_fetch:
                last_fetch = datetime.datetime.fromisoformat(last_fetch)
                next_fetch = last_fetch + datetime.timedelta(
                    seconds=MONLAB_UPDATE_DELAY
                )
                now = datetime.datetime.now(tz=datetime.timezone.utc)

                if now < next_fetch:
                    delay = (next_fetch - now).seconds
                    LOGGER.info(f"Sleeping for {delay}s before monlab update...")
                    await asyncio.sleep(delay)

            data = (
                await client.get("https://hv-monsterdb-data.skk.moe/persistent.json")
            ).json()
            update = dict(
                created_at=datetime.datetime.now(tz=datetime.timezone.utc).isoformat(),
                data=orjson.dumps(data),
            )
            await db.execute(
                """
                INSERT INTO monlab (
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

    return loop.create_task(poll())


is_migration_done = asyncio.Event()


def create_log_parser_task(loop: asyncio.EventLoop, state):
    async def run():
        while not hasattr(state, "log_parser_pool"):
            await asyncio.sleep(0.5)

        pool: LogParserPool = state.log_parser_pool
        bldb = await BlDb.connect()

        logs_query = await bldb.select_all(
            """
                SELECT id, version
                FROM logs
                WHERE
                    version < :version
                    AND (
                        log IS NOT NULL
                        OR length(log_c) >= 50
                    )
                """,
            version=BlDb.PARSER_VERSION,
        )
        if len(logs_query) == 0:
            is_migration_done.set()
            return

        await bldb.delete_metadata("global_monsters_summary")

        DB_LOG.info(
            f"Migrating {len(logs_query):,} battle logs from v{logs_query[0]['version']} to v{BlDb.PARSER_VERSION}"
        )

        ids = [r["id"] for r in logs_query]
        for batch in batched(ids, 128):
            await parse_logs_cached(
                bldb,
                pool,
                batch,
                None,
                regenerate=True,
            )

        DB_LOG.info(f"Migration done")
        is_migration_done.set()

    return loop.create_task(run())


def create_global_monsters_task(loop: asyncio.EventLoop):
    async def poll():
        while True:
            await is_migration_done.wait()

            bldb = await BlDb.connect()

            has_raw = await bldb.has_metadata("global_monsters_summary")
            if has_raw:
                missing = await bldb.select_all(
                    """
                    SELECT g.id
                    FROM global_summary_progress g
                    INNER JOIN monsters_summary m
                        ON m.id = g.id
                    INNER JOIN logs l
                        ON l.id = g.id
                    WHERE g.monsters_done = 0
                    ORDER BY l.submitted_at ASC
                    """
                )
            else:
                missing = await bldb.select_all(
                    """
                    SELECT m.id
                    FROM monsters_summary m
                    INNER JOIN logs l
                        ON l.id = m.id
                    ORDER BY COALESCE(l.generated_at, l.published_at, l.submitted_at) ASC
                    """
                )
                await bldb.execute(
                    """
                    UPDATE global_summary_progress
                    SET monsters_done = 0;
                    """
                )
                await bldb.commit()

            if not missing:
                await asyncio.sleep(60)
                continue

            if has_raw:
                data = await bldb.select_metadata_json(
                    "global_monsters_summary",
                    with_orjson=True,
                )
            else:
                data = [
                    _init(None),
                    _init(365),
                    _init(90),
                    _init(7),
                    _init(1),
                ]

            DB_LOG.debug(f"Updating global monsters summary with {len(missing)} logs")
            for r in missing:
                summary_query = await _select_summary(bldb, r["id"])

                for d in data:
                    _merge(d, summary_query["data"], "add")

                    if d["days"] is not None:
                        expiry = summary_query["created_at"] + timedelta(days=d["days"])
                        d["expiry"].append([r["id"], expiry.isoformat()])

            for d in data:
                now = utcnow().isoformat()

                cutIdx = 0
                to_sub = []
                for idx in range(len(d["expiry"])):
                    id, expiry = d["expiry"][idx]
                    if expiry < now:
                        cutIdx = idx + 1
                        to_sub.append(id)
                    else:
                        break

                d["expiry"] = d["expiry"][:cutIdx]

                for id in to_sub:
                    summary_query = await _select_summary(bldb, id)
                    _merge(d, summary_query["data"], "sub")

            await bldb.insert_metadata(
                "global_monsters_summary",
                data,
                with_orjson=True,
            )
            await bldb.commit()
            DB_LOG.debug(f"Done updating global monsters summary")

            await asyncio.sleep(60)
            continue

    async def _select_summary(bldb: BlDb, id: str):
        r = await bldb.select_one(
            """
            SELECT
                m.data,
                COALESCE(l.generated_at, l.published_at, l.submitted_at) created_at
            FROM monsters_summary m
            INNER JOIN logs l
                ON l.id = m.id
            WHERE m.id = :id
            """,
            id=id,
        )
        return dict(
            data=orjson.loads(r["data"]),
            created_at=datetime.datetime.fromisoformat(r["created_at"]),
        )

    def _init(days: int | None):
        soa_template = lambda: dict(count=[], total=[])
        return dict(
            days=days,
            round_count=0,
            mid_to_idx=dict(),
            expiry=[],
            monsters=dict(
                mid=[],
                name=[],
                hp=[],
                level=[],
                appearances=[],
                damage=dict(
                    taken=dict(
                        attack=soa_template(),
                        skill=soa_template(),
                        spell=soa_template(),
                        other=soa_template(),
                    ),
                    given=dict(
                        attack=soa_template(),
                        skill=soa_template(),
                        spell=soa_template(),
                        other=soa_template(),
                    ),
                ),
            ),
        )

    def _merge(acc: dict, s: dict, mode: Literal["add", "sub"]):
        m = acc["monsters"]

        sgn = 1 if mode == "add" else -1
        acc["round_count"] += sgn * s["roundCount"]

        for sIdx in range(len(s["mid"])):
            # Allocate array entry
            k = str(s["mid"][sIdx])
            if k in acc["mid_to_idx"]:
                idx = acc["mid_to_idx"].get(k)
            else:
                idx = len(acc["mid_to_idx"])
                acc["mid_to_idx"][k] = idx
                m["mid"].append(s["mid"][sIdx])
                m["name"].append(s["name"][sIdx])
                m["hp"].append(s["hp"][sIdx])
                m["level"].append(s["level"][sIdx])
                m["appearances"].append(0)

                for k1 in m["damage"]:
                    for k2 in m["damage"][k1]:
                        for k3 in m["damage"][k1][k2]:
                            m["damage"][k1][k2][k3].append(0)

            # Update metadata (only if newer === "add" mode)
            if mode == "add":
                m["mid"][idx] = s["mid"][sIdx]
                m["name"][idx] = s["name"][sIdx]
                m["hp"][idx] = s["hp"][sIdx]
                m["level"][idx] = s["level"][sIdx]

            # Increment / decrement stats
            m["appearances"][idx] += sgn * s["appearances"][sIdx]
            for k1 in m["damage"]:
                for k2 in m["damage"][k1]:
                    for k3 in m["damage"][k1][k2]:
                        m["damage"][k1][k2][k3][idx] += (
                            sgn * s["damage"][k1][k2][k3][sIdx]
                        )

    return loop.create_task(poll())


def create_log_compression_task(loop: asyncio.EventLoop, state):
    async def poll():
        db = await BlDb.connect()
        pool: LogParserPool = state.log_parser_pool

        invalid = set()
        while True:
            rem = await db.select_all(
                """
                SELECT id
                FROM logs
                WHERE log_c is NULL AND log IS NOT NULL
                """
            )
            rem = [r for r in rem if r["id"] not in invalid]
            if not rem:
                await asyncio.sleep(30)
                continue

            log_progress = throttle(60)(
                lambda: (
                    DB_LOG.info(f"Compressing logs ({(idx) * 10} / {len(rem)}) ...")
                    if len(rem) > 10
                    else ""
                )
            )
            for idx, batch in enumerate(itertools.batched(rem, 10)):
                log_progress()
                logs = await asyncio.gather(
                    *[select_log_text(db, r["id"]) for r in rem]
                )
                for r, log, log_c in zip(rem, logs, await pool.compress(logs)):
                    if len(log_c) < 100:
                        DB_LOG.error(f"Invalid log length ({log_c}) for ({r['id']})")
                        invalid.add(r["id"])
                        continue
                        # raise Exception(len(log_c))

                    await db.execute(
                        """
                        UPDATE logs
                        SET 
                            log_c = :log_c,
                            log = NULL
                        WHERE id = :id
                        """,
                        dict(
                            log_c=log_c,
                            id=r["id"],
                            log=log,
                        ),
                    )

                if len(rem) > 10:
                    DB_LOG.info(f"Rem logs to compress: {len(rem) - (idx+1)*10:,}")
                await db.commit()

    return loop.create_task(poll())
