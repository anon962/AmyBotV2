from server.lib.battle_logs.parse_log import select_log_text
from config.log import TIME_LOG
from server.lib.battle_logs.parse_log import LogParserPool
from server.lib.battle_logs.battle_log_db import BlDb
import json
import hashlib
from server.utils.http import format_etag
from server.utils.http import get_etag_for_file
from fastapi import Request
from server.utils.http import serve_file_with_etag
import math
import orjson
from server.lib.battle_logs.parse_log import (
    parse_logs_cached,
    load_prices,
)
import random
import re
from fastapi import responses
from config import paths
from server.utils.sql import WhereBuilder
from server.utils.http import validate_user
from uuid import uuid4
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, Body

log_router = APIRouter()


@log_router.get("/api/battle_logs")
async def list_logs(
    id_user: str | None = None,
    key_user: str | None = None,
):
    return (
        await _select_all_logs(
            id_user=id_user,
            key_user=key_user,
        )
    )[0]


async def _select_all_logs(
    id_user: str | None = None,
    key_user: str | None = None,
    cond: WhereBuilder | None = None,
    cond_join: list[str] | None = None,
    cond_cols: list[str] | None = None,
    cond_vals: dict | None = None,
    order_by: str | None = None,
    order_by_desc=False,
    offset=0,
    limit=999_999,
):
    db = await BlDb.connect()
    t = TIME_LOG("_select_all_logs()")

    wb = WhereBuilder("AND")
    wb.add("l.version = :version")

    if key_user:
        await validate_user(db, id_user, key_user)

    if id_user and key_user:
        wb.add("l.id_user = :id_user")
    elif id_user and not key_user:
        wb.add("l.id_user = :id_user")
        wb.add("l.password IS NULL")
        wb.add("l.hide_user = 0")
        wb.add("COALESCE(l.published_at, l.submitted_at) <= :now")
    else:
        wb.add("l.password IS NULL")
        wb.add("COALESCE(l.published_at, l.submitted_at) <= :now")

    other_where_clause = ""
    other_col_clause = ""
    other_join_clause = ""
    if cond:
        other_where_clause = cond.print()[0]
        if cond_join:
            other_join_clause = "\n".join(cond_join)
        if cond_cols:
            other_col_clause = ", " + ", ".join(cond_cols)

    order_by_clause = ""
    if order_by:
        order_by_clause = (
            "ORDER BY " + order_by + " " + ("DESC" if order_by_desc else "ASC")
        )

    vals = dict(
        id_user=id_user,
        now=datetime.now(timezone.utc).isoformat(),
        version=BlDb.PARSER_VERSION,
        **(cond_vals or dict()),
    )

    template = f"""
        WITH l AS (
            SELECT
                l.id,
                CASE
                    WHEN hide_user = 0
                    THEN id_user
                    ELSE NULL END
                    id_user,
                COALESCE(l.published_at, l.submitted_at) added_at,
                COALESCE(l.generated_at, l.published_at, l.submitted_at) created_at,
                l.version
            FROM logs l
            {wb.print()[0]}
        )
        SELECT
            %COLS%
        FROM l bl
        LEFT JOIN users u
            ON u.id = bl.id_user
        {other_join_clause}
        {other_where_clause}
        {order_by_clause}
        %LIMIT_OFFSET%
    """

    count_query = await (
        await db.execute(
            template.replace(
                "%COLS%",
                f"""
                COUNT(*) count
                """,
            ).replace("%LIMIT_OFFSET%", ""),
            vals,
        )
    ).fetchone()
    count = count_query["count"]  # type: ignore
    t.log("count", 50)

    log_query = await (
        await db.execute(
            template.replace(
                "%COLS%",
                f"""
            bl.*,
            u.name
            {other_col_clause}
            """,
            ).replace(
                "%LIMIT_OFFSET%",
                f"""
            LIMIT {limit}
            OFFSET {offset}
            """,
            ),
            vals,
        )
    ).fetchall()
    t.log("select", 50)

    logs = []
    for r in log_query:
        r = dict(r)
        logs.append(r)

    return (logs, count)


async def _select_log(
    pool: LogParserPool,
    id: str,
    id_user: str | None = None,
    key_user: str | None = None,
    password: str | None = None,
    regenerate=False,
    events=False,
    details=False,
    search=False,
    monsters=False,
    raw=False,
):
    db = await BlDb.connect()

    if key_user:
        await validate_user(db, id_user, key_user)

    r = await (
        await db.execute(
            f"""
            WITH l AS (
                SELECT
                    id,
                    CASE
                        WHEN hide_user = 0
                        THEN id_user
                        ELSE NULL END
                        id_user,
                    COALESCE(published_at, submitted_at) added_at,
                    COALESCE(generated_at, published_at, submitted_at) created_at,
                    version
                FROM logs
                WHERE
                    id = :id
                    AND (
                        password = :password
                        OR (id_user = :id_user AND :key_user IS NOT NULL)
                        OR password IS NULL
                    )
            )
            SELECT
                l.*,
                u.name
            FROM l
            LEFT JOIN users u
                ON u.id = l.id_user
            """,
            dict(
                id=id,
                id_user=id_user,
                key_user=key_user,
                password=password,
            ),
        )
    ).fetchone()
    if not r:
        raise HTTPException(404)

    r = dict(r)
    r["log"] = await select_log_text(db, r["id"]) if raw else None

    stages = set(
        x
        for x in [
            "events" if events else None,
            "details" if details else None,
            "search" if search else None,
            "monsters" if monsters else None,
        ]
        if x
    )

    r["parsed"] = (
        await parse_logs_cached(
            db,
            pool,
            ids=[r["id"]],
            stages=stages,  # type: ignore
            regenerate=regenerate,
        )
    )[0]

    log = r["log"]
    del r["log"]
    r["log"] = log

    return r


@log_router.post("/api/battle_logs")
async def create_log(
    log: str = Body(...),
    id: str | None = Body(None),
    id_user: str | None = Body(None),
    key_user: str | None = Body(None),
    generated_at: str | None = Body(None),
    publish_at_dawn: bool = Body(False),
    password: str | None = Body(None),
    hide_user: bool = Body(False),
):
    return await create_log_legacy(
        log=log,
        id=id,
        id_user=id_user,
        key_user=key_user,
        generated_at=generated_at,
        publish_at_dawn=publish_at_dawn,
        password=password,
        hide_user=hide_user,
    )


@log_router.post("/battle_logs")
async def create_log_legacy(
    log: str = Body(...),
    id: str | None = Body(None),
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

    db = await BlDb.connect()

    if id:
        _validate_log_id(id)
    else:
        id = uuid4().hex

    if id_user:
        await validate_user(db, id_user, key_user)

    from_db = await db.select_one(
        """
        SELECT 
            id,
            id_user,
            generated_at,
            submitted_at,
            published_at,
            password,
            hide_user,
            version
        FROM logs
        WHERE id = :id
        """,
        id=id,
    )
    if from_db:
        from_db = dict(from_db)
        from_db["dupe"] = True
        return from_db

    r = dict(
        id=id,
        id_user=id_user,
        generated_at=(
            datetime.fromisoformat(generated_at).isoformat() if generated_at else None
        ),
        submitted_at=datetime.now(tz=timezone.utc).isoformat(),
        published_at=(None),
        log=log,
        password=password,
        hide_user=True if hide_user and id_user else False,
        version=BlDb.PARSER_VERSION,
    )

    if publish_at_dawn:
        now = datetime.now(tz=timezone.utc)
        r["published_at"] = (
            datetime(year=now.year, month=now.month, day=now.day) + timedelta(days=1)
        ).isoformat()

    await db.execute(
        """
        INSERT INTO logs (
            id,
            id_user,
            generated_at,
            submitted_at,
            published_at,
            log,
            password,
            hide_user,
            version
        ) VALUES (
            :id,
            :id_user,
            :generated_at,
            :submitted_at,
            :published_at,
            :log,
            :password,
            :hide_user,
            :version
        )
        """,
        r,
    )

    await db.commit()

    del r["log"]
    r["dupe"] = False
    return r


@log_router.get("/assets/hvlog.js")
def view_log_js(request: Request):
    return serve_file_with_etag(
        request=request,
        fp=(paths.ROOT_DIR / "HvLogV3" / "dist" / "server.js"),
        media_type="text/javascript",
        headers={},
    )


@log_router.get("/assets/hvlog.css")
def view_log_css(request: Request):
    return serve_file_with_etag(
        request=request,
        fp=(paths.ROOT_DIR / "HvLogV3" / "dist" / "server.css"),
        media_type="text/javascript",
        headers={},
    )


@log_router.get("/api/fapspreader.json")
async def get_prices(
    request: Request,
    is_isekai: bool = False,
):
    prices = json.dumps(await load_prices(is_isekai=is_isekai)).encode()
    etag = format_etag(
        hashlib.md5(prices).hexdigest(),
        False,
    )

    if etag == request.headers.get("If-None-Match"):
        return responses.Response(
            status_code=304,
            headers=dict(ETag=etag),
        )

    return responses.Response(
        prices,
        headers={
            "Content-Type": "application/json",
            "ETag": etag,
        },
    )


@log_router.get("/api/battle_logs/monsters.json")
async def get_monsters(request: Request):
    bldb = await BlDb.connect()
    data: bytes = await bldb.select_metadata(
        "global_monsters_summary",
    )  # type: ignore
    etag = format_etag(
        hashlib.md5(data).hexdigest(),
        False,
    )

    if etag == request.headers.get("If-None-Match"):
        return responses.Response(
            status_code=304,
            headers=dict(ETag=etag),
        )

    return responses.Response(
        data,
        headers={
            "Content-Type": "application/json",
            "ETag": etag,
        },
    )


@log_router.get("/api/hv-monsterdb.json")
async def get_monlab(request: Request):
    db = await BlDb.connect()
    data: bytes = await db.select_col(
        "data",
        """
        SELECT data
        FROM monlab
        ORDER BY created_at DESC
        """,
    )  # type: ignore
    etag = format_etag(
        hashlib.md5(data).hexdigest(),
        False,
    )

    if etag == request.headers.get("If-None-Match"):
        return responses.Response(
            status_code=304,
            headers=dict(ETag=etag),
        )

    return responses.Response(
        data,
        headers={
            "Content-Type": "application/json",
            "ETag": etag,
        },
    )


def _validate_user_name(name: str):
    if len(name) > 30 or len(name) <= 0 or name.startswith(" ") or name.endswith(" "):
        raise HTTPException(400, "Invalid username")

    if m := re.search(r"[^a-z0-9 ]", name, re.IGNORECASE):
        raise HTTPException(400, "Invalid username")


def _validate_log_id(id: str):
    if m := re.search(r"[^a-z0-9\-]", id, re.IGNORECASE):
        raise HTTPException(400, "Invalid username")


# fmt: off
name_pool_1 = [
    "Cerulean", "PitchBlack", "Periwinkle", "SkyBlue", "Rosewood", "White", "Violet", "Peach", "JadeGreen", "Gray", "Copper", "Indigo", "Orange", "BrightRed", "Red", "Auburn", "BloodRed", "Navy", "Black", "Maroon", "Crimson", "Violet", "Amber", "Slate", "Cobalt", "Onyx", "Ivory", "Jade", "Scarlet", "Umber",
] 
name_pool_2 = [
    "Gate", "Beast", "Sword", "Queen", "Knight", "Hippo", "Doe", "Hen", "Chicken", "Fox", "Dog", "Cat", "Mouse", "Spider", "Class", "Ship", "Weasel", "Badger", "Parrot", "Hawk", "Eagle", "Tiger", "Sheep", "Raccoon", "Qilin", "Rabbit", "Toad", "Dragon",
]
# fmt: on
def _generate_user_name():
    return random.choice(name_pool_1) + random.choice(name_pool_2)


async def _is_dupe_name(db, name: str):
    return bool(
        await (
            await db.execute(
                """
            SELECT 1 FROM users
            WHERE name = ?
            """,
                [name],
            )
        ).fetchone()
    )


@log_router.post("/api/users")
async def create_user(
    name: str | None = Body(None),
):
    return await create_user_legacy(
        name=name,
    )


@log_router.post("/users")
async def create_user_legacy(
    name: str | None = Body(None),
):
    db = await BlDb.connect()

    id = uuid4().hex
    key = uuid4().hex

    if name:
        _validate_user_name(name)
    else:
        idx = 0
        while True:
            idx += 1
            if idx > 1000:
                raise HTTPException(500, "name gen timeout")

            name = _generate_user_name()
            if not await _is_dupe_name(db, name):
                break

            name = name + random.randint(1, 999)
            if not await _is_dupe_name(db, name):
                break

        _validate_user_name(name)

    r = dict(
        id=id,
        key=key,
        name=name,
        created_at=datetime.now().isoformat(),
    )
    await db.execute(
        """
        INSERT INTO users (
            id, key, name, created_at
        ) VALUES (
            :id, :key, :name, :created_at
        )
        """,
        r,
    )
    await db.commit()

    return r


@log_router.patch("/api/users")
async def patch_user(
    id: str = Body(...),
    key: str = Body(...),
    name: str | None = Body(None),
):
    return await patch_user_legacy(
        id=id,
        key=key,
        name=name,
    )


@log_router.patch("/users")
async def patch_user_legacy(
    id: str = Body(...),
    key: str = Body(...),
    name: str | None = Body(None),
):
    db = await BlDb.connect()
    await validate_user(db, id, key)

    if name is not None:
        _validate_user_name(name)
        await db.execute(
            """
            UPDATE users
            SET name = ?
            WHERE id = ?
            """,
            [name, id],
        )
    await db.commit()

    r = dict(
        await db.select_one(
            """
        SELECT
            id,
            key,
            name
        FROM users
        WHERE id = :id
        """,
            id=id,
        )
    )  # type: ignore
    return r


@log_router.delete("/api/users")
async def delete_user(
    id: str = Body(...),
    key: str = Body(...),
    force: bool = Body(False),
):
    return await delete_user_legacy(
        id=id,
        key=key,
        force=force,
    )


@log_router.delete("/users")
async def delete_user_legacy(
    id: str = Body(...),
    key: str = Body(...),
    force: bool = Body(False),
):
    db = await BlDb.connect()
    await validate_user(db, id, key)

    has_logs = bool(
        await (
            await db.execute(
                """
                SELECT 1 FROM logs
                WHERE id_user = ?
                """,
                [id],
            )
        ).fetchone()
    )
    if has_logs and not force:
        return

    await db.execute(
        """
        DELETE FROM users
        WHERE id = ?
        """,
        [id],
    )
    await db.commit()


@log_router.post("/api/search_logs")
async def search_logs(
    request: Request,
    pageIdx: int = Body(...),
    pageSize: int = Body(40),
    battleType: list[str] | None = Body(None),
    completionType: list[str] | None = Body(None),
    primaryStyle: list[str] | None = Body(None),
    secondaryStyle: list[str] | None = Body(None),
    isImperil: bool | None = Body(None),
    startDate: str | None = Body(None),
    endDate: str | None = Body(None),
    sort: dict | None = Body(None),
    errors: dict | None = Body(None),
    idUser: str | None = Body(None),
    keyUser: str | None = Body(None),
    seen: list[str] | None = Body(None),
    roundMin: int | None = Body(None),
    roundMax: int | None = Body(None),
):
    join = ["LEFT JOIN search_summary search ON search.id = bl.id"]
    cols = ["search.data AS search_data"]
    order_by = "bl.created_at"
    order_by_desc = True

    pageSize = max(min(pageSize, 2_000), 1)

    wb = WhereBuilder("AND")
    vals = dict()
    if battleType:
        battle_type_wb = wb.add_builder(WhereBuilder("OR"))
        for idx, bt_id in enumerate(battleType):
            val_id = "bt" + str(idx)
            battle_type_wb.add(f"search.data ->> '$.meta.battleType.id' = :{val_id}")
            vals[val_id] = bt_id
    if completionType:
        ct_wb = wb.add_builder(WhereBuilder("OR"))
        for idx, ct_id in enumerate(completionType):
            val_id = "ct" + str(idx)
            ct_wb.add(f"search.data ->> '$.meta.completionType' = :{val_id}")
            vals[val_id] = ct_id
    if primaryStyle:
        primary_style_wb = wb.add_builder(WhereBuilder("OR"))
        for idx, sp_id in enumerate(primaryStyle):
            val_id = "sp" + str(idx)
            primary_style_wb.add(f"search.data ->> '$.style.primary' = :{val_id}")
            vals[val_id] = sp_id
    if secondaryStyle:
        secondary_style_wb = wb.add_builder(WhereBuilder("OR"))
        for idx, ss_id in enumerate(secondaryStyle):
            val_id = "ss" + str(idx)
            secondary_style_wb.add(f"search.data ->> '$.style.secondary' = :{val_id}")
            vals[val_id] = ss_id
    if isImperil is not None:
        wb.add(f"""search.data ->> '$.style.isImperil' = {int(isImperil)}""")
    if startDate:
        wb.add("bl.created_at >= :startDate")
        d = datetime.fromisoformat(startDate)
        if not d.tzinfo:
            d = d.replace(tzinfo=timezone.utc)
        vals["startDate"] = d.isoformat()
    if endDate:
        wb.add("bl.created_at <= :endDate")
        d = datetime.fromisoformat(endDate)
        if not d.tzinfo:
            d = d.replace(tzinfo=timezone.utc)
        vals["endDate"] = d.isoformat()
    if errors:
        wb_errors = wb.add_builder(WhereBuilder("OR"))
        error_keys = [
            "parsing",
            "inconsistentBattleTypes",
            "missingStart",
            "missingEnd",
            "dupes",
            "unknownSequence",
        ]
        for k in error_keys:
            if errors.get(k):
                wb_errors.add(f"search.data ->> '$.meta.errors.{k}' = 1")

        if errors.get("none"):
            wb_error_none = wb_errors.add_builder(WhereBuilder("AND"))
            for k in error_keys:
                wb_error_none.add(f"search.data ->> '$.meta.errors.{k}' = 0")
    if roundMin is not None:
        wb.add("COALESCE(search.data ->> '$.meta.round.max', 1) >= :roundMin")
        vals["roundMin"] = roundMin
    if roundMax is not None:
        wb.add("COALESCE(search.data ->> '$.meta.round.max', 1) <= :roundMax")
        vals["roundMax"] = roundMax

    if sort:
        match sort["type"]:
            case "date":
                order_by = "bl.created_at"
            case "profit":
                order_by = "search.data ->> '$.finances.profit'"
            case "turns":
                order_by = "search.data ->> '$.meta.turnCount'"

        if sort.get("order"):
            order_by_desc = sort["order"] == "desc"

    id_user = (idUser or "").strip() or None
    key_user = (keyUser or "").strip() or None

    logs, log_count = await _select_all_logs(
        cond=wb,
        cond_join=join,
        cond_cols=cols,
        cond_vals=vals,
        limit=pageSize,
        offset=pageSize * pageIdx,
        order_by=order_by,
        order_by_desc=order_by_desc,
        id_user=id_user,
        key_user=key_user,
    )

    needs_parse = [l["id"] for l in logs if l["id"] not in set(seen or [])]
    parsed = {
        id: p
        for id, p in zip(
            needs_parse,
            await parse_logs_cached(
                bldb=await BlDb.connect(),
                pool=request.app.state.log_parser_pool,
                ids=needs_parse,
                stages=set(["search"]),
                # regenerate=True,
            ),
        )
    }

    results = [
        (
            dict(
                id=l["id"],
                meta=dict(
                    startedAt=_py_iso_to_js_iso(l["created_at"]),
                    endedAt=_py_iso_to_js_iso(l["created_at"]),
                    importAt=None,
                    version=l["version"],
                    world="persistent",
                    user_id=l["id_user"],
                    user_name=l["name"],
                ),
                search=parsed[l["id"]]["search"],
            )
            if l["id"] in parsed
            else dict(
                id=l["id"],
                meta=None,
                search=None,
            )
        )
        for l in logs
    ]

    content = orjson.dumps(
        dict(
            currPage=pageIdx,
            lastPage=math.ceil(len(logs) / pageSize),
            resultCount=log_count,
            pageSize=pageSize,
            results=results,
        )
    )

    return responses.Response(
        content=content,
        headers={"Content-Type": "application/json"},
    )


@log_router.get("/api/battle_logs/{id:str}")
async def read_log(
    request: Request,
    id: str,
    id_user: str | None = None,
    key_user: str | None = None,
    password: str | None = None,
    events: bool = False,
    details: bool = False,
    search: bool = False,
    monsters: bool = False,
    raw: bool = False,
):
    return await _select_log(
        pool=request.app.state.log_parser_pool,
        id=id,
        id_user=id_user,
        key_user=key_user,
        password=password,
        events=events,
        details=details,
        search=search,
        monsters=monsters,
        raw=raw,
    )


def __serve_hvlog_template(request: Request):
    return _serve_hvlog_template(request)


for path in ("/logs", "/logs/{id:str}", "/mobs"):
    log_router.add_api_route(
        path,
        __serve_hvlog_template,
        methods=["GET"],
    )


def _serve_hvlog_template(request: Request):
    template_file = paths.ROOT_DIR / "HvLogV3" / "src" / "server.html"

    html_etag, is_weak, _ = get_etag_for_file(template_file)
    js_etag, is_weak, _ = get_etag_for_file(
        paths.ROOT_DIR / "HvLogV3" / "dist" / "server.js"
    )
    css_etag, is_weak, _ = get_etag_for_file(
        paths.ROOT_DIR / "HvLogV3" / "dist" / "server.css"
    )

    combined_etag = format_etag(html_etag + js_etag + css_etag, is_weak)

    if combined_etag == request.headers.get("If-None-Match"):
        return responses.Response(
            status_code=304,
            headers=dict(ETag=combined_etag),
        )

    return responses.Response(
        content=(template_file).read_bytes(),
        headers=dict(ETag=combined_etag),
    )


def _py_iso_to_js_iso(date: str):
    return date.replace("+00:00", "") + "Z"
