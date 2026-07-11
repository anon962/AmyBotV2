from config.paths import ROOT_DIR
import asyncio
import re
import json
from config.paths import DATA_DIR


async def main():
    log = json.loads((DATA_DIR / "tmp" / "battlelog.json").read_text())

    sorted: list[str] = []
    buffer: list[str] = []

    def flush():
        nonlocal buffer
        buffer.reverse()
        sorted.extend(buffer)
        buffer = []

    for ln in log:
        if re.fullmatch(r"[-+]+", ln):
            flush()
        else:
            buffer.append(ln)
    flush()

    proc = await asyncio.create_subprocess_exec(
        "pnpm",
        "-C",
        str(ROOT_DIR / "web-log"),
        "exec",
        "tsx",
        "src/cli.ts",
        "stats",
        "v91",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate(
        input="\n".join(sorted).encode("utf-8"),
    )
    if stderr:
        print(stderr)
    if stdout:
        print(json.loads(stdout.decode("utf-8")))


asyncio.run(main())
