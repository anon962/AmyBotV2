import orjson
from server.lib import SERVER_LOGGER
import zstd  # type: ignore
from tqdm import tqdm
import subprocess
from config.paths import ROOT_DIR, PRICES_FILE
import json
from typing import Any, IO


HvEvent = dict[str, Any]


def select_log_text(db, id: str):
    r = db.execute(
        """
        SELECT
            CASE WHEN log_c IS NOT NULL THEN log_c
                ELSE log
                END AS log,
            log_c IS NOT NULL AS compressed
        FROM battle_logs
        WHERE id = ?
        """,
        [id],
    ).fetchone()

    if r["compressed"]:
        dict_query = db.execute(
            """
            SELECT value FROM meta WHERE key = 'battle_log_compression_dict'
            """
        ).fetchone()
        zstd_dict = zstd.ZstdDict(dict_query["value"])

        return zstd.decompress(
            r["log"],
            zstd_dict=zstd_dict,  # type: ignore
        )
    else:
        return r["log"]


def parse_logs_cached(db, ids: list[str], regenerate=False):
    data = {id: None for id in ids}
    if not regenerate:
        for id in ids:
            r = db.execute(
                """
                SELECT data
                FROM battle_logs_summary_stats
                WHERE id = ?
                """,
                [id],
            ).fetchone()
            if r:
                data[id] = orjson.loads(r["data"])

    missing = [id for id in data if data[id] is None]
    if missing:
        logs = [select_log_text(db, id) for id in missing]
        parsed = parse_logs(logs)

        for id, p in zip(missing, parsed):
            db.execute(
                """
                INSERT OR REPLACE INTO battle_logs_summary_stats (
                    id, data
                ) VALUES (
                    ?, ?
                )
                """,
                [id, orjson.dumps(p)],
            )
            db.commit()

            data[id] = p

    if missing:
        SERVER_LOGGER.info(f"Summarized {len(missing)} battle logs")

    return [data[id] for id in ids]


def parse_logs(logs: list[str]):
    proc = subprocess.Popen(
        ["pnpm", "-C", str(ROOT_DIR / "web-log"), "exec", "tsx", "src/cli.ts"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    def send(req: dict):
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
        pbar = logs if len(logs) < 10 else tqdm(logs)
        for text in pbar:
            stdin: IO = proc.stdin  # type: ignore
            stdout: IO = proc.stdout  # type: ignore
            stderr: IO = proc.stderr  # type: ignore

            parsed = send(
                (
                    dict(
                        type="parse",
                        logText=text,
                    )
                )
            )

            stats = send(
                (
                    dict(
                        type="stats",
                        entries=parsed["entries"],
                    )
                )
            )
            data.append(
                dict(
                    events=parsed["entries"],
                    **stats,
                )
            )
        return data
    finally:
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
        else:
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
