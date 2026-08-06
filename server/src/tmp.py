import time
import json
import orjson
from server.lib.battle_logs.battle_log_db import BlDb
import asyncio
from server.lib.battle_logs.parse_log import LogParserPool


async def main():
    db = await BlDb.connect()
    pool = LogParserPool(1)

    rs = [
        dict(
            # text=json.dumps(orjson.loads(r["d"])),
            text=r["d"],
            turns=r["turns"],
        )
        for r in await db.select_all(
            """
            SELECT
                --t.data d,
                t.log d,
                s.data ->> '$.meta.turnCount' turns
            --FROM events t
            FROM logs t
            LEFT JOIN search_summary s
                ON s.id = t.id
            WHERE turns IS NOT NULL
            ORDER BY RANDOM()
            LIMIT 50
            """,
        )
    ]

    turns_total = sum(r["turns"] for r in rs)
    print(f"turns={turns_total:,}")
    print()

    size_raw = sum([len(r["text"].encode()) for r in rs])
    print(f"size_raw={size_raw:,}")
    print(f"raw_pt={size_raw/turns_total:.1f}")
    print()

    st = time.perf_counter()
    logs_c = await pool.compress([r["text"] for r in rs])
    end = time.perf_counter()
    size_c = sum(len(x) for x in logs_c)
    print(f"size_c={size_c:,}")
    print(f"c_pt={size_c/turns_total:.1f}")
    print(f"{((end-st) * 1000) * 10**3 / turns_total:.0f}us pt")
    print()

    r = size_c / size_raw
    print(f"r={r:.1%}")
    pool.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
