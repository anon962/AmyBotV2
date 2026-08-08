from config.paths import DATA_DIR
import sqlite3
from typing import TypeAlias

from config import paths

Db: TypeAlias = sqlite3.Connection


def init_db() -> Db:
    db = sqlite3.connect(paths.DB_FILE)

    # db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys = ON")

    db.row_factory = sqlite3.Row

    # Super
    with db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS super_auctions (
                id                          TEXT,

                title                       TEXT    NOT NULL,
                end_time                    REAL    NOT NULL,
                is_complete                 REAL,
                last_fetch_time             REAL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS super_equips (
                id                  TEXT,
                id_auction          TEXT,

                name                TEXT        NOT NULL,
                eid                 INTEGER     NOT NULL,
                key                 TEXT        NOT NULL,
                is_isekai           INTEGER     NOT NULL,
                level               INTEGER,
                stats               TEXT        NOT NULL,       --json

                price               INTEGER,
                bid_link            TEXT,
                next_bid            INTEGER     NOT NULL,
                buyer               TEXT,
                seller              TEXT        NOT NULL,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES super_auctions (id)
            ) STRICT;
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS super_equips_id_auction ON super_equips (id_auction)"
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS super_mats (
                id                  TEXT,
                id_auction          TEXT,

                name                TEXT        NOT NULL,
                quantity            INTEGER     NOT NULL,
                unit_price          REAL,

                price               INTEGER,
                bid_link            TEXT,
                next_bid            INTEGER     NOT NULL,
                buyer               TEXT,
                seller              TEXT        NOT NULL,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES super_auctions (id)
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS super_fails (
                id              TEXT,
                id_auction      TEXT,
                                
                summary         TEXT,
                html            TEXT,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES super_auctions (id)
            ) STRICT;
            """
        )

    # Kedama
    with db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS kedama_auctions (
                id                          TEXT,

                title_short                 TEXT    NOT NULL,
                title                       TEXT    NOT NULL,
                start_time                  REAL    NOT NULL,
                is_complete                 REAL,
                last_fetch_time             REAL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS kedama_equips (
                id                  TEXT,
                id_auction          TEXT,

                name                TEXT        NOT NULL,
                eid                 INTEGER     NOT NULL,
                key                 TEXT        NOT NULL,
                is_isekai           INTEGER     NOT NULL,
                level               INTEGER,
                stats               TEXT        NOT NULL,       --json

                price               INTEGER,
                start_bid           INTEGER,
                post_index          INTEGER,
                buyer               TEXT,
                seller              TEXT,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES kedama_auctions (id)
            ) STRICT;
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS kedama_equips_id_auction ON kedama_equips (id_auction)"
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS kedama_mats (
                id                  TEXT,
                id_auction          TEXT,

                name                TEXT        NOT NULL,
                quantity            INTEGER     NOT NULL,
                unit_price          REAL,

                price               INTEGER,
                start_bid           INTEGER,
                post_index          INTEGER,
                buyer               TEXT,
                seller              TEXT,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES kedama_auctions (id)
            ) STRICT;
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS kedama_mats_id_auction ON kedama_mats (id_auction)"
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS kedama_fails_item (
                id              TEXT,
                id_auction      TEXT,

                summary         TEXT,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES kedama_auctions (id)
            ) STRICT;
            """
        )

        # sirius
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sirius_auctions (
                id                          TEXT,

                title_short                 TEXT    NOT NULL,
                title                       TEXT    NOT NULL,
                start_time                  REAL    NOT NULL,
                is_complete                 REAL,
                last_fetch_time             REAL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sirius_equips (
                id                  TEXT,
                id_auction          TEXT,

                name                TEXT        NOT NULL,
                eid                 INTEGER     NOT NULL,
                key                 TEXT        NOT NULL,
                is_isekai           INTEGER     NOT NULL,
                level               INTEGER,
                stats               TEXT        NOT NULL,       --json

                price               INTEGER,
                start_bid           INTEGER,
                buyer               TEXT,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES sirius_auctions (id) ON DELETE CASCADE
            ) STRICT;
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS sirius_equips_id_auction ON sirius_equips (id_auction)"
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sirius_equips_seller (
                id              TEXT,
                id_auction      TEXT,

                name            TEXT        NOT NULL,
                uid             INTEGER     NOT NULL,
                post_index      INTEGER,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id, id_auction) REFERENCES sirius_equips (id, id_auction) ON DELETE CASCADE
            ) STRICT;
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS sirius_equips_seller_id_auction ON sirius_equips_seller (id_auction)"
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sirius_fails (
                id              TEXT,
                id_auction      TEXT,

                summary         TEXT,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id, id_auction) REFERENCES sirius_equips (id, id_auction)
            ) STRICT;
            """
        )

    # region: misc
    with db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS misc_auctions (
                id                      TEXT,
                type                    TEXT    NOT NULL,
                type_value              REAL,
                title                   TEXT    NOT NULL,
                end_time                REAL    NOT NULL,
                last_fetch_time         REAL,
                PRIMARY KEY (id)
            ) STRICT;
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS misc_equips (
                id                  TEXT,
                id_auction          TEXT,

                name                TEXT        NOT NULL,
                eid                 INTEGER     NOT NULL,
                key                 TEXT        NOT NULL,
                is_isekai           INTEGER     NOT NULL,
                level               INTEGER,
                stats               TEXT        NOT NULL,       --json

                price               INTEGER,
                bid_link            TEXT,
                start_bid           INTEGER     NOT NULL,
                buyer               TEXT,
                seller              TEXT        NOT NULL,

                PRIMARY KEY (id, id_auction),
                FOREIGN KEY (id_auction) REFERENCES misc_auctions (id)
            ) STRICT;
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS misc_equips_id_auction ON misc_equips (id_auction)"
        )

    # Discord
    with db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS discord_watch_more (
                id              INTEGER,

                channel         INTEGER      NOT NULL,
                user            INTEGER     NOT NULL,
                pages           TEXT        NOT NULL,
                last_visible    INTEGER     NOT NULL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS discord_watch_change (
                id              INTEGER,

                channel         INTEGER      NOT NULL,
                user            INTEGER     NOT NULL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )

    # Lottery
    with db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS lottery_weapon (
                id          INTEGER,

                date        REAL        NOT NULL,
                tickets     INTEGER     NOT NULL,
                
                -- Grand prize (equip)
                "1_prize"     TEXT,
                "1_user"      TEXT        NOT NULL,

                -- Core prize (prize column isn't important)
                "1b_prize"    TEXT        NOT NULL,
                "1b_user"     TEXT,

                -- Prize column contains json: '[quantity, "item_name"]'
                "2_prize"     TEXT        NOT NULL,
                "2_user"      TEXT        NOT NULL,
                "3_prize"     TEXT        NOT NULL,
                "3_user"      TEXT        NOT NULL,
                "4_prize"     TEXT        NOT NULL,
                "4_user"      TEXT        NOT NULL,
                "5_prize"     TEXT        NOT NULL,
                "5_user"      TEXT        NOT NULL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )

        db.execute(
            """
                CREATE TABLE IF NOT EXISTS lottery_armor (
                    id          INTEGER,

                    date        REAL        NOT NULL,   --start time
                    tickets     INTEGER     NOT NULL,
                    
                    -- Grand prize (equip)
                    "1_prize"     TEXT,
                    "1_user"      TEXT        NOT NULL,

                    -- Core prize (prize column isn't important)
                    "1b_prize"    TEXT        NOT NULL,
                    "1b_user"     TEXT,

                    -- Prize column contains json: '[quantity, "item_name"]'
                    "2_prize"     TEXT        NOT NULL,
                    "2_user"      TEXT        NOT NULL,
                    "3_prize"     TEXT        NOT NULL,
                    "3_user"      TEXT        NOT NULL,
                    "4_prize"     TEXT        NOT NULL,
                    "4_user"      TEXT        NOT NULL,
                    "5_prize"     TEXT        NOT NULL,
                    "5_user"      TEXT        NOT NULL,

                    PRIMARY KEY (id)
                ) STRICT;
                """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS lottery_armor (
                id          INTEGER,

                date        REAL        NOT NULL,   --start time
                tickets     INTEGER     NOT NULL,
                
                -- Grand prize (equip)
                "1_prize"     TEXT,
                "1_user"      TEXT        NOT NULL,

                -- Core prize (prize column isn't important)
                "1b_prize"    TEXT        NOT NULL,
                "1b_user"     TEXT,

                -- Prize column contains json: '[quantity, "item_name"]'
                "2_prize"     TEXT        NOT NULL,
                "2_user"      TEXT        NOT NULL,
                "3_prize"     TEXT        NOT NULL,
                "3_user"      TEXT        NOT NULL,
                "4_prize"     TEXT        NOT NULL,
                "4_user"      TEXT        NOT NULL,
                "5_prize"     TEXT        NOT NULL,
                "5_user"      TEXT        NOT NULL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS equips (
                id              INTEGER         NOT NULL,
                key             TEXT            NOT NULL,

                updated_at      TEXT            NOT NULL,

                data            TEXT,           --json

                PRIMARY KEY (id, key)
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS equips_html (
                id              INTEGER,
                key             TEXT            NOT NULL,

                created_at      TEXT            NOT NULL,

                html            TEXT            NOT NULL
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS equip_words (
                word        TEXT        PRIMARY KEY,
                count       INTEGER     NOT NULL
            ) STRICT;
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key         TEXT        PRIMARY KEY,
                value       TEXT        NOT NULL
            ) STRICT;
            """
        )

        db.executescript((DATA_DIR / "insert_misc_auctions_1.sql").read_text())

    return db


def select_metadata(db: Db, key: str, default: str | None = None) -> str | None:
    r = db.execute(
        """
        SELECT value FROM metadata
        WHERE key = ?
        """,
        [key],
    ).fetchone()

    if r is not None:
        return r["value"]
    elif default:
        return default
    else:
        return None


def insert_metadata(db: Db, key: str, value: str):
    db.execute(
        """
        INSERT OR REPLACE INTO metadata (
            key, value
        ) VALUES (
            ?, ?
        )
        """,
        [key, value],
    )
