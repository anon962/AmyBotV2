from config.paths import LOG_DIR
import os
import base64
import asyncio
import orjson
from myutils import PoolWorker
from myutils import WorkerProcessPool
from server.lib.battle_logs.battle_log_db import BlDb
from myutils import flatten
import asyncio
from itertools import batched
from asyncio import subprocess
from typing import Literal
from typing import TypedDict
import orjson
from server.lib import SERVER_LOGGER
import zstd
import subprocess
from config.paths import ROOT_DIR
import json
from typing import IO


class LogParserPool:
    class _Worker(PoolWorker):
        @classmethod
        def init(cls):
            super().init()
            cls.state["proc"] = cls._spawn_proc()

        @classmethod
        async def close(cls, state: dict):
            state["proc"].kill()
            state["proc"].wait()

        @classmethod
        def _spawn_proc(cls):
            return subprocess.Popen(
                [
                    "pnpm",
                    "-C",
                    str(ROOT_DIR / "HvLogV3"),
                    "exec",
                    "vite-node",
                    "--logLevel",
                    "silent",
                    "-c",
                    "vite.server.ts",
                    "src/cli.ts",
                ],
                env=dict(**os.environ, NODE_OPTIONS="--trace-uncaught"),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )

        @classmethod
        async def _parse(
            cls,
            proc: subprocess.Popen,
            reqs: list[_ParseRequest],
            **kwargs,
        ):
            try:
                stdin: IO = proc.stdin
                stdout: IO = proc.stdout
                stderr: IO = proc.stderr

                log_fp = LOG_DIR / "web_cli.log"
                if log_fp.stat().st_size > 10 * 1024 * 1024:
                    log_fp.unlink()

                def send(req: _ParseRequest):
                    req["stages"] = list(req["stages"])

                    stdin.write(json.dumps(req) + "\n")
                    stdin.flush()
                    resp = stdout.readline()
                    try:
                        result = json.loads(resp)
                    except Exception:
                        err = ""
                        err = stderr.readlines()

                        req_debug = dict(**req)
                        for k in ["log", "events", "prices"]:
                            if k in req and req[k] is not None:
                                req_debug[k] = f"({k})"

                        SERVER_LOGGER.exception(
                            f"Bad response <{resp}> <{err}> for request <{json.dumps(req_debug)[:300]}>"
                        )
                        raise

                    return result

                data = []
                for req in reqs:
                    parsed = send(req)
                    data.append(parsed)

                return data
            except Exception:
                proc.kill()
                proc.wait()
                cls.state["proc"] = cls._spawn_proc()
                raise

        @classmethod
        async def _compress(
            cls,
            proc: subprocess.Popen,
            reqs: list[str],
            **kwargs,
        ):
            try:
                stdin: IO = proc.stdin
                stdout: IO = proc.stdout
                stderr: IO = proc.stderr

                def send(r: str):
                    req = dict(
                        type="compress",
                        data=r,
                    )

                    stdin.write(json.dumps(req) + "\n")
                    stdin.flush()
                    resp64: str = stdout.readline()
                    resp = base64.b64decode(resp64)
                    return resp

                result = []
                for r in reqs:
                    parsed = send(r)
                    result.append(parsed)

                return result
            except Exception:
                proc.kill()
                proc.wait()

                try:
                    err = stderr.readlines()
                except Exception:
                    err = ""
                SERVER_LOGGER.error(err)

                cls.state["proc"] = cls._spawn_proc()
                raise

    def __init__(self, n: int = 4):
        self.pool = WorkerProcessPool(
            n=n,
            worker_cls=LogParserPool._Worker,
        )

    def close(self):
        self.pool.close()

    async def parse(self, reqs: list[_ParseRequest], batch_size=30):
        return flatten(
            await asyncio.gather(
                *[
                    self.pool.submit(
                        LogParserPool._Worker._parse,
                        reqs=xs,
                    )
                    for xs in batched(reqs, batch_size)
                ]
            )
        )

    async def compress(self, data: list[str], batch_size=1) -> list[bytes]:
        return flatten(
            await asyncio.gather(
                *[
                    self.pool.submit(
                        LogParserPool._Worker._compress,
                        reqs=xs,
                    )
                    for xs in batched(data, batch_size)
                ]
            )
        )


async def select_log_text(db, id: str):
    r = await (
        await db.execute(
            """
            SELECT
                CASE WHEN log_c IS NOT NULL THEN log_c
                    ELSE log
                    END AS log,
                log_c IS NOT NULL AS compressed,
                log as aa
            FROM logs
            WHERE id = ?
            """,
            [id],
        )
    ).fetchone()

    if r["compressed"]:
        return zstd.decompress(r["log"]).decode("utf-8")
    else:
        return r["log"]


_parse_lock = asyncio.Lock()


async def parse_logs_cached(
    bldb: BlDb,
    pool: LogParserPool,
    ids: list[str],
    stages: set[_ParseStage] | None,
    regenerate=False,
):
    async with _parse_lock:
        stages = (
            stages
            if stages is not None
            else set(["events", "details", "search", "monsters"])
        )

        async def select(id: str, table: str, cache: dict):
            if id not in cache:
                r = await (
                    await bldb.execute(
                        f"""
                        SELECT data
                        FROM {table}
                        WHERE id = ?
                        """,
                        [id],
                    )
                ).fetchone()

                if r:
                    cache[id] = orjson.loads(r["data"])
                else:
                    cache[id] = None

            return cache[id]

        events_cache = dict()
        details_cache = dict()
        search_cache = dict()
        monsters_cache = dict()
        select_events = lambda id: select(id, "events", events_cache)
        select_details = lambda id: select(id, "details_summary", details_cache)
        select_search = lambda id: select(id, "search_summary", search_cache)
        select_monsters = lambda id: select(id, "monsters_summary", monsters_cache)

        reqs = []
        prices = None
        for id in ids:
            req = _ParseRequest(
                type="parse",
                id=id,
                stages=set(),
                prices=None,
                log=None,
                events=None,
                details=None,
                monsters=None,
            )

            if regenerate:
                req["stages"] = set(["events", "details", "search", "monsters"])
                prices = prices or await load_prices()
                req["prices"] = prices
                req["log"] = await select_log_text(bldb, id)
                reqs.append(req)
                continue

            if "events" in stages:
                if not await select_events(id):
                    req["stages"].add("events")
            if "details" in stages:
                if not await select_details(id):
                    req["stages"].add("details")
            if "search" in stages:
                if not await select_search(id):
                    req["stages"].add("search")
            if "monsters" in stages:
                if not await select_monsters(id):
                    req["stages"].add("monsters")

            if req["stages"]:
                reqs.append(req)
            else:
                continue

            if "monsters" in req["stages"]:
                if req["events"]:
                    pass
                elif await select_events(id):
                    req["events"] = await select_events(id)
                else:
                    req["log"] = req["log"] or await select_log_text(bldb, id)
                    req["stages"].add("events")

            if "search" in req["stages"]:
                if req["details"]:
                    pass
                elif await select_details(id):
                    req["details"] = await select_details(id)
                elif not req["events"] and await select_events(id):
                    req["events"] = await select_events(id)
                    req["stages"].add("details")
                else:
                    req["log"] = req["log"] or await select_log_text(bldb, id)
                    req["stages"].add("details")
                    req["stages"].add("events")

                prices = prices or await load_prices()
                req["prices"] = prices

            if "details" in req["stages"]:
                if req["events"]:
                    pass
                elif await select_events(id):
                    req["events"] = await select_events(id)
                else:
                    req["log"] = req["log"] or await select_log_text(bldb, id)
                    req["stages"].add("events")

            if "events" in req["stages"]:
                req["log"] = req["log"] or await select_log_text(bldb, id)

        if reqs:
            SERVER_LOGGER.info(f"Summarizing {len(reqs)} battle logs")
            parsed = await pool.parse(reqs)

            for req, res in zip(reqs, parsed):
                id = req["id"]
                if res["events"]:
                    # await bldb.execute(
                    #     """
                    #     INSERT OR REPLACE INTO events (
                    #         id, data
                    #     ) VALUES (
                    #         ?, ?
                    #     )
                    #     """,
                    #     [id, orjson.dumps(res["events"])],
                    # )
                    events_cache[id] = res["events"]

                    await bldb.execute(
                        """
                        UPDATE logs
                        SET version = :version
                        WHERE id = :id
                        """,
                        dict(
                            version=BlDb.PARSER_VERSION,
                            id=id,
                        ),
                    )
                if res["details"]:
                    await bldb.execute(
                        """
                        INSERT OR REPLACE INTO details_summary (
                            id, data
                        ) VALUES (
                            ?, ?
                        )
                        """,
                        [id, orjson.dumps(res["details"])],
                    )
                    details_cache[id] = res["details"]
                if res["search"]:
                    await bldb.execute(
                        """
                        INSERT OR REPLACE INTO search_summary (
                            id, data
                        ) VALUES (
                            ?, ?
                        )
                        """,
                        [id, orjson.dumps(res["search"])],
                    )
                    search_cache[id] = res["search"]
                if res["monsters"]:
                    await bldb.execute(
                        """
                        INSERT OR REPLACE INTO monsters_summary (
                            id, data
                        ) VALUES (
                            ?, ?
                        )
                        """,
                        [id, orjson.dumps(res["monsters"])],
                    )
                    monsters_cache[id] = res["monsters"]

                await bldb.commit()

        return [
            dict(
                events=events_cache[id] if "events" in stages else None,
                details=details_cache[id] if "details" in stages else None,
                search=search_cache[id] if "search" in stages else None,
                monsters=monsters_cache[id] if "monsters" in stages else None,
            )
            for id in ids
        ]


async def load_prices(is_isekai=False):
    bldb = await BlDb.connect()

    tbl = "prices" if not is_isekai else "prices_isekai"
    prices = await bldb.select_col_json(
        "data",
        f"""
        SELECT data
        FROM {tbl}
        ORDER BY created_at DESC
        """,
        with_orjson=True,
    )

    by_name = dict()
    for info in prices:
        if not info["sparkline"] or not info["sparkline"][-1]:
            # SERVER_LOGGER.error(f"No price average in {info}")
            continue

        unit_price = info["sparkline"][-1] / info["batch_size"]

        by_name[info["name"]] = unit_price

    by_name["Credits"] = 1
    if "Precursor Artifact" in by_name:
        by_name["Chaos Token"] = by_name["Precursor Artifact"] / 10

    return by_name


_ParseStage = Literal["events", "details", "search"]


class _ParseRequest(TypedDict):
    type: Literal["parse"]
    stages: set[_ParseStage]
    prices: dict | None
    log: str | None
    events: list[dict] | None
    details: dict | None
    monsters: dict | None
