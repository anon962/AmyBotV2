from pathlib import Path

ROOT_DIR = Path(__file__).parent.parent.parent.parent

CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"

CACHE_DIR = DATA_DIR / "cache"
LOG_DIR = DATA_DIR / "logs"
PERMS_DIR = DATA_DIR / "perms"
TMP_DIR = DATA_DIR / "tmp"

DB_FILE = DATA_DIR / "db.sqlite"
RANGES_FILE = DATA_DIR / "ranges.json"
PRICES_FILE = DATA_DIR / "prices.json"
SECRETS_FILE = CONFIG_DIR / "secrets.toml"
DISCORD_CONFIG = CONFIG_DIR / "discord_config.toml"
PFP_DIR = CACHE_DIR / "pfps"

for dir in [CONFIG_DIR, DATA_DIR, CACHE_DIR, LOG_DIR, PERMS_DIR, PFP_DIR]:
    if not dir.exists():
        dir.mkdir(parents=True, exist_ok=True)

for file in [SECRETS_FILE, DISCORD_CONFIG]:
    assert file.exists(), file
