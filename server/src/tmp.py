import requests
import re
import json
from config.paths import DATA_DIR

log = json.loads((DATA_DIR / "tmp" / "battlelog.json").read_text())

sorted: list[str] = []
buffer: list[str] = []


def flush():
    global buffer
    buffer.reverse()
    sorted.extend(buffer)
    buffer = []


for ln in log:
    if re.fullmatch(r"[-+]+", ln):
        flush()
    else:
        buffer.append(ln)
flush()


resp = requests.post(
    "https://hvdata.gisadan.dev/battle_logs",
    headers={
        "Content-Type": "application/json",
    },
    json={
        "log": "\n".join(sorted),
        "id_user": "test",
        "key_user": "123",
    },
)

print(resp)
