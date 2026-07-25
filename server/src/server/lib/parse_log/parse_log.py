import traceback
from typing import Literal
from typing import TypedDict
import orjson
from server.lib import SERVER_LOGGER
import zstd  # type: ignore
from tqdm import tqdm
import subprocess
from config.paths import ROOT_DIR, PRICES_FILE
import json
from typing import Any, IO


HvEvent = dict[str, Any]


async def select_log_text(db, id: str):
    r = await (
        await db.execute(
            """
            SELECT
                CASE WHEN log_c IS NOT NULL THEN log_c
                    ELSE log
                    END AS log,
                log_c IS NOT NULL AS compressed
            FROM logs
            WHERE id = ?
            """,
            [id],
        )
    ).fetchone()

    if r["compressed"]:
        dict_query = await (
            await db.execute(
                """
                SELECT value FROM meta WHERE key = 'battle_log_compression_dict'
                """
            )
        ).fetchone()
        zstd_dict = zstd.ZstdDict(dict_query["value"])

        return zstd.decompress(
            r["log"],
            zstd_dict=zstd_dict,  # type: ignore
        )
    else:
        return r["log"]


async def parse_logs_cached(
    db,
    ids: list[str],
    stages: set[_ParseStage],
    regenerate=False,
):
    events_cache = dict()
    details_cache = dict()
    search_cache = dict()

    async def select(id: str, table: str, cache: dict):
        if id not in cache:
            r = await (
                await db.execute(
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

    select_events = lambda id: select(id, "events", events_cache)
    select_details = lambda id: select(id, "details_summary", details_cache)
    select_search = lambda id: select(id, "search_summary", search_cache)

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
        )

        if regenerate:
            req["stages"] = set(["events", "details", "search"])
            prices = prices or load_prices()
            req["prices"] = prices
            req["log"] = await select_log_text(db, id)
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

        if req["stages"]:
            reqs.append(req)

        if "search" in req["stages"]:
            if req["details"]:
                pass
            elif await select_details(id):
                req["details"] = await select_details(id)
            elif not req["events"] and await select_events(id):
                req["events"] = await select_events(id)
                req["stages"].add("details")
            else:
                req["log"] = req["log"] or await select_log_text(db, id)
                req["stages"].add("details")
                req["stages"].add("events")

            prices = prices or load_prices()
            req["prices"] = prices

        if "details" in req["stages"]:
            if req["events"]:
                pass
            elif await select_events(id):
                req["events"] = await select_events(id)
            else:
                req["log"] = req["log"] or await select_log_text(db, id)
                req["stages"].add("details")
                req["stages"].add("events")

        if "events" in req["stages"]:
            req["log"] = req["log"] or await select_log_text(db, id)

    if reqs:
        parsed = parse_logs(reqs)
        for req, res in zip(reqs, parsed):
            id = req["id"]
            if res["events"]:
                db.execute(
                    """
                    INSERT OR REPLACE INTO events (
                        id, data
                    ) VALUES (
                        ?, ?
                    )
                    """,
                    [id, orjson.dumps(res["events"])],
                )
                events_cache[id] = res["events"]
            if res["details"]:
                db.execute(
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
                db.execute(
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

            db.commit()

    if reqs:
        SERVER_LOGGER.info(f"Summarized {len(reqs)} battle logs")

    return [
        dict(
            events=events_cache.get(id),
            details=details_cache.get(id),
            search=search_cache.get(id),
        )
        for id in ids
    ]


def parse_logs(reqs: list[_ParseRequest]):
    proc = subprocess.Popen(
        ["pnpm", "-C", str(ROOT_DIR / "HvLogV3"), "exec", "tsx", "src/cli.ts"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    stdin: IO = proc.stdin  # type: ignore
    stdout: IO = proc.stdout  # type: ignore
    stderr: IO = proc.stderr  # type: ignore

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
            SERVER_LOGGER.exception(
                f"Bad response <{resp}> <{err}> for request <{json.dumps(req)[:300]}>"
            )
            raise

        return result

    data = []
    try:
        pbar = reqs if len(reqs) < 10 else tqdm(reqs)
        for req in pbar:
            parsed = send(req)
            data.append(parsed)

        return data
    finally:
        traceback.print_exc()
        proc.kill()


def humanize_battle_type(meta: dict):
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


def humanize_fighting_style(combat: dict):
    try:
        p = combat["style"]["primary"]
        s = combat["style"]["secondary"]

        if p and not s:
            return p["name"]
        elif p and s:
            return f"{p['name']} + {s['name']}"
    except Exception:
        print(combat)
        raise


def _summarize_equips(drops: dict):
    equips = []
    for name, count in drops.items():
        if "magnificent" in name.lower():
            equips.append(dict(name=name, value=1))
        elif "legendary" in name.lower():
            equips.append(dict(name=name, value=2))
        elif "peerless" in name.lower():
            equips.append(dict(name=name, value=3))

    equips.sort(key=lambda x: x["value"], reverse=True)
    equips = [x["name"] for x in equips]

    return equips


def load_prices():
    prices = json.loads(PRICES_FILE.read_text())

    by_name = dict()
    for info in prices:
        if not info["sparkline"] or not info["sparkline"][0]:
            # SERVER_LOGGER.error(f"No price average in {info}")
            continue

        unit_price = info["sparkline"][0] / info["batch_size"]

        by_name[info["name"]] = unit_price

    by_name["Credits"] = 1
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
