from server.lib.battle_logs.battle_log_db import BlDb
from fastapi import Request
import hashlib
from pathlib import Path
from fastapi import responses
from fastapi import HTTPException
import sqlite3
import asyncio
import contextlib
import time
from typing import Any, Generator, Literal
from uuid import uuid4

from aiohttp import ClientSession
from botasaurus.browser import Driver, browser
from bs4 import BeautifulSoup
from yarl import URL

from config import SERVER_LOGGER
from config.paths import TMP_DIR


async def do_get(
    url: str | URL,
    session: ClientSession | None = None,
    content_type: Literal["html", "text", "json"] = "html",
    headers: dict | None = None,
) -> Any:
    """Perform a GET

    Args:
        url:
        session: For accumulating cookies
        content_type: Whether to return a BeautifulSoup instance, str, or list / dict

    Raises:
        Exception:
        ValueError:
    """
    session_ = session or create_session()

    headers = headers or dict()

    SERVER_LOGGER.info(f"GET {url} {headers}")
    resp = await session_.get(url, headers=headers)
    if resp.status != 200:
        raise Exception(resp.status)

    match content_type:
        case "html":
            result = await resp.text(encoding="utf-8")
            result = BeautifulSoup(result, "lxml")
        case "text":
            result = await resp.text(encoding="utf-8", errors="ignore")
        case "json":
            result = await resp.json(encoding="utf-8")
        case default:
            raise Exception(content_type)

    if session is None:
        await session_.close()

    return result


_DRIVER: Driver = None  # type: ignore


@contextlib.contextmanager
def init_driver(
    **kwargs,
) -> Generator[Driver, None, None]:
    global _DRIVER

    @browser(reuse_driver=True)
    def _init_driver(driver: Driver, _):
        global _DRIVER
        _DRIVER = driver

    if not _DRIVER:
        _init_driver(**kwargs)

    try:
        if not _DRIVER._browser.tabs:
            _DRIVER.get("https://google.com")
    except Exception:
        SERVER_LOGGER.exception("Rebooting driver")
        _init_driver(**kwargs)

    yield _DRIVER


async def emulate_browser_request(url: str):
    fp = TMP_DIR / "browser.html"
    with init_driver() as driver:
        SERVER_LOGGER.info(f"Emulating browser GET for {url}")
        tab = driver.get(url, bypass_cloudflare=True)
        fp.write_text(driver.page_html)
        return driver.page_html


async def emulate_browser_download(url: str):
    filename = uuid4().hex
    with init_driver() as driver:
        SERVER_LOGGER.info(f"Emulating browser download for {url}")
        tab = driver.get(url, bypass_cloudflare=True)
        tab.set_download_path(str(TMP_DIR))

        tab.download_file(url, filename=filename)

        fp = None
        start = time.time()
        elapsed = 0.0
        while not fp and elapsed < 1.0:
            elapsed = time.time() - start

            fp = next(
                (fp for fp in TMP_DIR.glob("*") if fp.stem == filename),
                None,
            )
            if fp:
                break
            else:
                await asyncio.sleep(0.025)
        if not fp:
            raise FileNotFoundError()

        return fp


async def do_post(
    url: URL,
    data: Any = None,
    session: ClientSession | None = None,
    content_type: Literal["html", "text", "json"] = "html",
) -> Any:
    session_ = session or create_session()

    SERVER_LOGGER.info(f"POST {url}")
    resp = await session_.post(url, data=data)
    if resp.status != 200:
        raise Exception(resp.status)

    match content_type:
        case "html":
            result = await resp.text(encoding="utf-8")
            result = BeautifulSoup(result, "lxml")
        case "text":
            result = await resp.text(encoding="utf-8")
        case "json":
            result = await resp.json(encoding="utf-8")
        case default:
            raise Exception(content_type)

    if session is None:
        await session_.close()

    return result


def create_session():
    session = ClientSession(
        headers={
            # https://github.com/aio-libs/aiohttp/issues/3904#issuecomment-632661245
            "Connection": "keep-alive"
        }
    )
    return session


async def validate_user(
    db: BlDb,
    id_user: str | None,
    key_user: str | None,
):
    if not id_user:
        raise HTTPException(400, "Missing user id")

    if not key_user:
        raise HTTPException(400, "Missing user key")

    is_valid = bool(
        await (
            await db.execute(
                "SELECT 1 FROM users WHERE id = ? AND key = ?",
                [id_user, key_user],
            )
        ).fetchone()
    )

    if not is_valid:
        raise HTTPException(400, "Invalid user id or key")


def serve_file_with_etag(
    request: Request,
    fp: Path,
    by: Literal["hash", "metadata"] = "metadata",
    headers: dict | None = None,
    **kwargs,
):
    etag, is_weak, content = get_etag_for_file(fp, by)
    etag = format_etag(etag, is_weak)

    if etag == request.headers.get("If-None-Match"):
        return responses.Response(
            status_code=304,
            headers=dict(ETag=etag),
        )

    content = content or fp.read_bytes()

    headers = dict(headers) if headers else dict()
    headers["ETag"] = etag

    return responses.Response(
        content=content,
        headers=headers,
        **kwargs,
    )


def get_etag_for_file(
    fp: Path,
    by: Literal["hash", "metadata"] = "metadata",
):
    content = None
    is_weak = False
    match by:
        case "hash":
            content = fp.read_bytes()
            etag = hashlib.md5(content).hexdigest()
            is_weak = False
        case _:
            stat = fp.stat()
            etag = "|".join(str(x) for x in [stat.st_size, stat.st_mtime])
            is_weak = True

    return (etag, is_weak, content)


def format_etag(raw: str, is_weak: bool):
    etag = f'''"{raw}"'''
    if is_weak:
        etag = "W/" + etag
    return etag
