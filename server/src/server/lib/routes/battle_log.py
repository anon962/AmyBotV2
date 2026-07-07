from server.lib import SERVER_LOGGER
from config.paths import DATA_DIR
from server.lib.parse_log.stats import load_prices
import json
from fastapi.responses import HTMLResponse
from config import paths
from server.lib.parse_log.parse_log import parse_log
from server.utils.sql import WhereBuilder
from server.utils.http import validate_user
from uuid import uuid4
from datetime import datetime, timezone, timedelta
from server.lib.db import init_db
from fastapi import APIRouter, HTTPException, Body
from compression import zstd

log_router = APIRouter()


@log_router.get("/battle_logs")
def list_logs(
    id_user: str | None = Body(None),
    key_user: str | None = Body(None),
):
    return _select_all_logs(
        id_user=id_user,
        key_user=key_user,
    )


@log_router.get("/battle_logs")
def _select_all_logs(
    id_user: str | None = None,
    key_user: str | None = None,
    full=False,
):
    db = init_db()

    wb = WhereBuilder("AND")

    if key_user:
        validate_user(db, id_user, key_user)

    if id_user:
        wb.add("bl.id_user = :id_user")

        if not key_user:
            wb.add("bl.password IS NULL")
            wb.add("bl.hide_user = 0")
    else:
        wb.add("bl.password IS NULL")

    rs = db.execute(
        f"""
        SELECT
            bl.id,
            CASE
                WHEN hide_user = 0
                THEN id_user
                ELSE NULL END
                id_user,
            COALESCE(bl.published_at, bl.submitted_at) added_at,
            COALESCE(bl.generated_at, bl.published_at, bl.submitted_at) created_at,
            {"log" if full else "NULL as log"}
        FROM battle_logs bl

        {wb.print()[0]}
        """,
        dict(id_user=id_user),
    ).fetchall()

    logs = []
    for r in rs:
        if not r["log"]:
            del r["log"]
        logs.append(dict(r))

    return logs


@log_router.get("/battle_logs/{id:str}")
def read_log(
    id: str,
    id_user: str | None = Body(None),
    key_user: str | None = Body(None),
    password: str | None = Body(None),
):
    return _select_log(
        id=id,
        id_user=id_user,
        key_user=key_user,
        password=password,
    )


def _select_log(
    id: str,
    id_user: str | None = None,
    key_user: str | None = None,
    password: str | None = None,
):
    db = init_db()

    if key_user:
        validate_user(db, id_user, key_user)

    r = db.execute(
        f"""
        SELECT
            bl.id,
            CASE
                WHEN hide_user = 0
                THEN id_user
                ELSE NULL END
                id_user,
            COALESCE(bl.published_at, bl.submitted_at) added_at,
            COALESCE(bl.generated_at, bl.published_at, bl.submitted_at) created_at,
            bl.log,
            bl.log_c
        FROM battle_logs bl
        WHERE
            bl.id = :id
            AND (
                bl.password = :password
                OR (bl.id_user = :id_user AND :key_user IS NOT NULL)
                OR password IS NULL
            )
        """,
        dict(
            id=id,
            id_user=id_user,
            key_user=key_user,
            password=password,
        ),
    ).fetchone()
    if not r:
        raise HTTPException(404)

    r = dict(r)

    if r["log_c"]:
        dict_query = db.execute(
            """
            SELECT value FROM meta WHERE key = 'battle_log_compression_dict'
            """
        ).fetchone()
        zstd_dict = zstd.ZstdDict(dict_query["value"])

        r["log"] = zstd.decompress(
            r["log_c"],
            zstd_dict=zstd_dict,
        )

    del r["log_c"]

    r["parsed"] = parse_log(r["log"])  # type: ignore

    log = r["log"]
    del r["log"]
    r["log"] = log

    return r


@log_router.post("/battle_logs")
def create_log(
    log: str = Body(...),
    id_user: str | None = Body(None),
    key_user: str | None = Body(None),
    generated_at: str | None = Body(None),
    publish_at_dawn: bool = Body(False),
    password: str | None = Body(None),
    hide_user: bool = Body(False),
):
    # turns * text length * margin
    if len(log) > 10_000 * 1_000 * 10:
        raise HTTPException(400, "Log too long")

    db = init_db()

    id = uuid4().hex

    if id_user:
        validate_user(db, id_user, key_user)

    r = dict(
        id=id,
        id_user=id_user,
        generated_at=(
            datetime.fromisoformat(generated_at).isoformat() if generated_at else None
        ),
        submitted_at=datetime.now(tz=timezone.utc).isoformat(),
        published_at=(
            (datetime.now() + timedelta(days=1)).isoformat if publish_at_dawn else None
        ),
        log=log,
        password=password,
        hide_user=True if hide_user and id_user else False,
    )

    db.execute(
        """
        INSERT INTO battle_logs (
            id,
            id_user,
            generated_at,
            submitted_at,
            published_at,
            log,
            password,
            hide_user
        ) VALUES (
            :id,
            :id_user,
            :generated_at,
            :submitted_at,
            :published_at,
            :log,
            :password,
            :hide_user
        )
        """,
        r,
    )

    db.commit()

    return r


@log_router.get("/logs/{id:str}", response_class=HTMLResponse)
def view_log(
    id: str,
    id_user: str | None = Body(None),
    key_user: str | None = Body(None),
    password: str | None = Body(None),
):
    log = _select_log(
        id=id,
        id_user=id_user,
        key_user=key_user,
        password=password,
    )

    web_log = dict(
        id="",
        meta=dict(
            start="",
            lastUpdate="",
            version=0,
            world="persistent",
        ),
        compressed=False,
        entries=[
            dict(type="event", event=ev)
            for ev in log["parsed"]["events"]
            if ev["event_type"] not in ["JPX_TURN_DIVIDER", "JPX_ROUND_DIVIDER"]
        ],
    )

    prices = load_prices()

    template = (paths.SRC_DIR / "web-log" / "src" / "index.html").read_text()

    template = template.replace(
        "%JS%", (paths.SRC_DIR / "web-log" / "dist" / "web-log.js").read_text()
    )
    template = template.replace(
        "%CSS%", (paths.SRC_DIR / "web-log" / "dist" / "web-log.css").read_text()
    )
    template = template.replace(
        "%DATA%",
        f"""
        var process = {{
            env: {{
                NODE_ENV: "production"
            }}
        }}

        var web_log = ({json.dumps(web_log)})

        var prices = ({json.dumps(prices)})
        """,
    )

    return template


@log_router.get("/logs/", response_class=HTMLResponse)
def view_all_logs(
    id_user: str | None = Body(None),
    key_user: str | None = Body(None),
):
    logs = _select_all_logs(
        id_user=id_user,
        key_user=key_user,
        full=True,
    )

    logs.sort(
        key=lambda l: l["created_at"],
        reverse=True,
    )

    html_rows = []
    for l in logs:
        parsed = parse_log(l["log"])

        meta = parsed["meta"]
        name = f"{meta['type_alias'] or meta['type']}"
        if meta["did_flee"]:
            name += f" ({meta['current_round']} / {meta['max_round']})"

        html_rows.append(
            f"""
            <tr>
                <td><a href="/logs/{l['id']}">{name}</a></td>
                <td>{parsed['num_turns']:,}</td>
                <td>{datetime.fromisoformat(l['created_at']).strftime("%Y-%m-%d %H:%M")}</td>
            </tr>
            """.strip()
        )

        # <td>{l['id_user'] or '(anonymous)'}</td>

    template = (DATA_DIR / "log_list_template.html").read_text()
    template = template.replace("%ROWS%", "\n".join(html_rows))
    template = template.replace(
        "%CSS%", (paths.SRC_DIR / "web-log" / "dist" / "web-log.css").read_text()
    )

    return template
