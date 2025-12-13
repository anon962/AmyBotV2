import asyncio
import io
from pathlib import Path
from typing import Any, Callable, Iterable, TypeAlias

import aiohttp
import PIL
import tomlkit
from PIL import Image

from utils.http import emulate_browser_download


def compose_1arg_fns(*fns):
    def compose(f1, f2):
        return lambda x: f1(f2(x))

    wrapped = lambda x: x
    for fn in fns:
        wrapped = compose(fn, wrapped)
    return wrapped


def load_toml(fp: Path | str):
    if isinstance(fp, str):
        fp = Path(fp)
    return tomlkit.parse(fp.read_text(encoding="utf-8"))


def dump_toml(data: tomlkit.TOMLDocument, fp: Path | str) -> None:
    if isinstance(fp, str):
        fp = Path(fp)

    with open(fp, "w") as file:
        tomlkit.dump(data, file)


def split_lst(lst: list, condition: Callable[[Any], bool]) -> list[list]:
    result: list[list] = []

    buffer = []
    for x in lst:
        if condition(x):
            result.append(buffer)
            buffer = []
        else:
            buffer.append(x)

    if len(buffer):
        result.append(buffer)

    return result


PILImage: TypeAlias = Image.Image


async def download_image(
    url: str,
    headers: dict[str, str] | None = None,
    **kwargs,
) -> PILImage:
    buffer, err = await _download_image(url, headers or dict(), **kwargs)
    if err == 403:
        try:
            fp = await asyncio.get_running_loop().run_in_executor(
                None,
                emulate_browser_download,
                url,
            )
            buffer = fp.read_bytes()
        except FileNotFoundError:
            raise ValueError(err)
    if not buffer:
        raise ValueError(err)

    try:
        im = Image.open(io.BytesIO(buffer))
    except PIL.UnidentifiedImageError as e:
        raise ValueError() from e

    try:
        im.copy().verify()
    except Exception as e:
        raise ValueError() from e

    return im


def get_tally(xs: Iterable, fn):
    counts = dict()

    for x in xs:
        k, v = fn(x)
        counts.setdefault(k, [])
        counts[k].append(v)

    return counts


def take_batches(it, n: int):
    batch = []
    try:
        while True:
            for idx in range(n):
                batch.append(next(it))

            yield batch
            batch = []
    except StopIteration:
        if batch:
            yield batch


async def _download_image(
    url: str,
    headers: dict,
    chunk_size=8192,
    max_size=10 * 1024**2,
) -> tuple[bytearray, None] | tuple[None, str | int]:
    buffer = bytearray()
    async with aiohttp.ClientSession() as session:
        resp = await session.get(url, headers=headers)
        if resp.status != 200:
            return None, resp.status

        async for chunk in resp.content.iter_chunked(chunk_size):
            buffer += chunk
            if len(buffer) > max_size:
                return None, "overflow"

    return buffer, None
