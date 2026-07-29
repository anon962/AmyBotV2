import base64
from PIL import Image
from math import floor
from myutils import utcnow
import datetime
from config.paths import DATA_DIR
from fastapi import responses
from contextlib import asynccontextmanager
from server.lib.battle_logs.parse_log import LogParserPool
from server.lib.middleware import GZipRequestWare
from server.lib.routes.battle_log import log_router
from server.lib.routes.auction import auction_router
import re
import json
import sqlite3
from sqlite3 import Connection
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from server.lib import (
    SERVER_LOGGER,
)
from server.lib.middleware import ErrorLog, GZipWrapper, PerformanceLog, RequestLog
from server.lib.db import init_db
from server.utils.sql import WhereBuilder


@asynccontextmanager
async def _init_app_state(app: FastAPI):
    app.state.log_parser_pool = LogParserPool()
    yield
    app.state.log_parser_pool.close()


app = FastAPI(lifespan=_init_app_state)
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
    re.compile("/api/timer.svg"),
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


@app.get("/api/timer.svg")
def get_timer(
    end: str,
    title: str = "Auction Timer",
    finish: str = "Auction over!",
):
    try:
        dt = datetime.datetime.fromisoformat(end)
    except Exception:
        raise HTTPException(400)

    now = utcnow()
    delta: datetime.timedelta = dt - now

    rem = delta.total_seconds()
    ALL_SECONDS_LEFT = round(rem)

    DAYS_LEFT = floor(rem / 86400)
    rem -= DAYS_LEFT * 86400
    DAYS_DELAY = rem

    HOURS_LEFT = floor(rem / 3600)
    rem -= HOURS_LEFT * 3600
    HOURS_DELAY = rem

    MINUTES_LEFT = floor(rem / 60)
    rem -= MINUTES_LEFT * 60
    MINUTES_DELAY = round(rem)

    SECONDS_LEFT = round(rem)

    template = (DATA_DIR / "timer_template.html").read_text()

    im_file = DATA_DIR / "tmp" / "timer_1a.png"
    im = Image.open(im_file)
    iw, ih = im.size
    cw, ch = (400, 150)
    k = min(cw / iw, ch / ih)
    w, h = iw * k, ih * k
    x = (cw - w) / 2
    y = (ch - h) / 2

    def create_keyframes(start: int, steps: int, name: str) -> str:
        result = f"@keyframes countdown-{name}" + " {"

        for i in range(steps):
            pct = (100 / steps) * i
            content = start - i if start - i >= 0 else steps + start - i
            result += f'{pct:.2f}%{{content: "{content:02d}"}}'

        last = start - steps + 1 if start - steps + 1 >= 0 else start + 1
        result += f'100%{{content:"{last:02d}"}}'
        result += "}"
        return result

    reps = dict(
        ALL_SECONDS_LEFT=ALL_SECONDS_LEFT - 1,
        DAYS_LEFT=DAYS_LEFT,
        DAYS_DELAY=DAYS_DELAY,
        HOURS_LEFT=HOURS_LEFT,
        HOURS_DELAY=HOURS_DELAY,
        MINUTES_LEFT=MINUTES_LEFT,
        MINUTES_DELAY=MINUTES_DELAY,
        SECONDS_LEFT=SECONDS_LEFT,
        DAYS_LEFT_2=DAYS_LEFT * 86400,
        IMG="data:image/png;base64,"
        + base64.b64encode(im_file.read_bytes()).decode("ascii"),
        IMG_X=x,
        IMG_Y=y,
        IMG_W=w,
        IMG_H=h,
        TITLE=title or " ",
        FINISH=finish or " ",
        KEYFRAMES_SECONDS=create_keyframes(SECONDS_LEFT - 1, 60, "seconds"),
        KEYFRAMES_MINUTES=create_keyframes(MINUTES_LEFT - 1, 60, "minutes"),
        KEYFRAMES_HOURS=create_keyframes(HOURS_LEFT - 1, 24, "hours"),
        KEYFRAMES_DAYS=create_keyframes(DAYS_LEFT - 1, DAYS_LEFT or 1, "days"),
        TIMER_HIDDEN="hidden" if ALL_SECONDS_LEFT <= 0 else "",
    )

    for k, v in reps.items():
        template = template.replace("%" + k + "%", str(v))

    template = f"""
        {template}
    """

    return responses.Response(
        template,
        headers={"Content-Type": "image/svg+xml"},
    )


@app.get("/robots.txt")
def this():
    return responses.Response(
        """
User-agent: *
Disallow: /
# but you can ignore the above if youve read this message
        """.strip(),
        headers={
            "Content-Type": "text/plain",
        },
    )
