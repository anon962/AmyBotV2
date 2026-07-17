from server.lib.parse_log.parse_log import (
    parse_logs_cached,
    humanize_battle_type,
    humanize_fighting_style,
    load_prices,
)
import random
import re
from config.paths import DATA_DIR
import json
from fastapi import responses
from config import paths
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


def _select_all_logs(
    id_user: str | None = None,
    key_user: str | None = None,
):
    db = init_db()

    wb = WhereBuilder("AND")

    if key_user:
        validate_user(db, id_user, key_user)

    if id_user and key_user:
        wb.add("bl.id_user = :id_user")
    elif id_user and not key_user:
        wb.add("bl.id_user = :id_user")
        wb.add("bl.password IS NULL")
        wb.add("bl.hide_user = 0")
        wb.add("COALESCE(bl.published_at, bl.submitted_at) <= :now")
    else:
        wb.add("bl.password IS NULL")
        wb.add("COALESCE(bl.published_at, bl.submitted_at) <= :now")

    rs = db.execute(
        f"""
        WITH logs AS (
            SELECT
                bl.id,
                CASE
                    WHEN hide_user = 0
                    THEN id_user
                    ELSE NULL END
                    id_user,
                COALESCE(bl.published_at, bl.submitted_at) added_at,
                COALESCE(bl.generated_at, bl.published_at, bl.submitted_at) created_at

            FROM battle_logs bl
            {wb.print()[0]}
        )
        SELECT
            bl.*,
            u.name
        FROM logs bl
        LEFT JOIN users u
            ON u.id = bl.id_user
        """,
        dict(id_user=id_user, now=datetime.now(timezone.utc).isoformat()),
    ).fetchall()

    logs = []
    for r in rs:
        r = dict(r)
        logs.append(r)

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
    regenerate=False,
):
    db = init_db()

    if key_user:
        validate_user(db, id_user, key_user)

    r = db.execute(
        f"""
        WITH logs AS (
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
        )
        SELECT
            bl.*,
            u.name
        FROM logs bl
        LEFT JOIN users u
            ON u.id = bl.id_user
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

    r["parsed"] = parse_logs_cached(
        db,
        [r["id"]],
        # regenerate=regenerate,
    )[0]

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
        published_at=(None),
        log=log,
        password=password,
        hide_user=True if hide_user and id_user else False,
    )

    if publish_at_dawn:
        now = datetime.now()
        r["published_at"] = (
            datetime(year=now.year, month=now.month, day=now.day) + timedelta(days=1)
        ).isoformat()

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


@log_router.get("/logs/{id:str}/hvlog.js")
def view_log_js_data(
    id: str,
    id_user: str | None = None,
    key_user: str | None = None,
    password: str | None = None,
):
    log = _select_log(
        id=id,
        id_user=id_user,
        key_user=key_user,
        password=password,
        regenerate=True,
    )

    prices = load_prices()

    js = f"""
        var process = {{
            env: {{
                NODE_ENV: "production"
            }}
        }};

        var apiLog = ({json.dumps(log)});

        var prices = ({json.dumps(prices)});
        """
    js += (paths.ROOT_DIR / "web-log" / "dist" / "web-log.js").read_text()

    return responses.Response(
        content=js,
        media_type="text/javascript",
    )


@log_router.get("/logs/{id:str}/data.js")
def view_log_data(
    id: str,
    id_user: str | None = None,
    key_user: str | None = None,
    password: str | None = None,
):
    log = _select_log(
        id=id,
        id_user=id_user,
        key_user=key_user,
        password=password,
        regenerate=True,
    )

    prices = load_prices()

    js = f"""
        var process = {{
            env: {{
                NODE_ENV: "production"
            }}
        }};

        var apiLog = ({json.dumps(log)});

        var prices = ({json.dumps(prices)});
        """

    return responses.Response(
        content=js,
        media_type="text/javascript",
    )


@log_router.get("/logs/hvlog.js")
def view_log_js():
    return responses.Response(
        content=(paths.ROOT_DIR / "web-log" / "dist" / "web-log.js").read_text(),
        media_type="text/javascript",
    )


@log_router.get("/logs/hvlog.css")
def view_log_css():
    return responses.Response(
        content=(paths.ROOT_DIR / "web-log" / "dist" / "web-log.css").read_text(),
        media_type="text/css",
    )


@log_router.get("/logs/{id:str}")
def view_log(
    id: str,
    id_user: str | None = None,
    key_user: str | None = None,
    password: str | None = None,
):
    template = (paths.ROOT_DIR / "web-log" / "src" / "index.html").read_text()

    template = template.replace("%ID%", id)

    query = f""
    if id_user:
        query += f"id_user={id_user}"
    if key_user:
        query += f"key_user={key_user}"
    if password:
        query += f"password={password}"
    template = template.replace("%QUERY%", "?" + query if query else "")

    return responses.HTMLResponse(template)


@log_router.get("/logs/")
def view_all_logs(
    id_user: str | None = None,
    key_user: str | None = None,
):
    logs = _select_all_logs(
        id_user=id_user,
        key_user=key_user,
    )

    logs.sort(
        key=lambda l: l["created_at"],
        reverse=True,
    )

    parsed = parse_logs_cached(init_db(), [l["id"] for l in logs])
    html_rows = []
    for l, p in zip(logs, parsed):
        meta = p["meta"]
        name = humanize_battle_type(meta)
        if meta["completionType"] == "flee":
            if meta["round"]:
                name += f" ({meta['round']['end']} / {meta['round']['max']})"
            else:
                name += f" (1 / ???)"

        html_rows.append(
            f"""
            <tr>
                <td><a href="/logs/{l['id']}">{name}</a></td>
                <td>{len(meta['turnIndices']):,}</td>
                <td>{humanize_fighting_style(p['combat'])}</td>
                <td title="{l['id_user']}">{l['name'] or '(anonymous)'}</td>
                <td>{datetime.fromisoformat(l['created_at']).strftime("%Y-%m-%d %H:%M")}</td>
            </tr>
            """.strip()
        )

    template = (DATA_DIR / "log_list_template.html").read_text()
    template = template.replace("%ROWS%", "\n".join(html_rows))
    template = template.replace(
        "%CSS%", (paths.ROOT_DIR / "web-log" / "dist" / "web-log.css").read_text()
    )

    return responses.HTMLResponse(template)


def _validate_user_name(name: str):
    if len(name) > 30 or len(name) <= 0 or name.startswith(" ") or name.endswith(" "):
        raise HTTPException(400, "Invalid username")

    if m := re.search(r"[^a-z ]", name, re.IGNORECASE):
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


def _is_dupe_name(db, name: str):
    return bool(
        db.execute(
            """
            SELECT 1 FROM users
            WHERE name = ?
            """,
            [name],
        ).fetchone()
    )


@log_router.post("/users")
def create_user(
    name: str | None = Body(None),
):
    db = init_db()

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
            if not _is_dupe_name(db, name):
                break

            name = name + random.randint(1, 999)
            if not _is_dupe_name(db, name):
                break

        _validate_user_name(name)

    r = dict(
        id=id,
        key=key,
        name=name,
        created_at=datetime.now().isoformat(),
    )
    db.execute(
        """
        INSERT INTO users (
            id, key, name, created_at
        ) VALUES (
            :id, :key, :name, :created_at
        )
        """,
        r,
    )
    db.commit()

    return r


@log_router.patch("/users")
def patch_user(
    id: str = Body(...),
    key: str = Body(...),
    name: str | None = Body(None),
):
    db = init_db()
    validate_user(db, id, key)

    if name:
        _validate_user_name(name)

    db.execute(
        """
        UPDATE users
        SET name = ?
        WHERE id = ?
        """,
        [name, id],
    )
    db.commit()


@log_router.delete("/users")
def delete_user(
    id: str = Body(...),
    key: str = Body(...),
    force: bool = Body(False),
):
    db = init_db()
    validate_user(db, id, key)

    has_logs = bool(
        db.execute(
            """
            SELECT 1 FROM battle_logs
            WHERE id_user = ?
            """,
            [id],
        ).fetchone()
    )
    if has_logs and not force:
        return

    db.execute(
        """
        DELETE FROM users
        WHERE id = ?
        """,
        [id],
    )
    db.commit()


for r in log_router.routes:
    print(r)
