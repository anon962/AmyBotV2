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

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS battle_logs (
                id              TEXT        NOT NULL,
                id_user         TEXT,

                generated_at    TEXT,
                submitted_at    TEXT        NOT NULL,
                published_at    TEXT,
                hide_user       INTEGER     NOT NULL,
                log             TEXT,
                log_c           BLOB,
                password        TEXT,

                PRIMARY KEY (id),
                FOREIGN KEY (id_user) REFERENCES users (id)
            ) STRICT;
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS battle_logs_events (
                id          TEXT        NOT NULL,
                data        BLOB        NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES battle_logs (id)
            ) STRICT;
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS battle_logs_details_summary (
                id          TEXT        NOT NULL,
                data        BLOB        NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES battle_logs (id)
            ) STRICT;
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS battle_logs_search_summary (
                id          TEXT        NOT NULL,
                data        BLOB        NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES battle_logs (id)
            ) STRICT;
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id          TEXT    NOT NULL,
                key         TEXT    NOT NULL,
                name        TEXT    NOT NULL,
                created_at  TEXT    NOT NULL,

                PRIMARY KEY (id)
            ) STRICT;
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_id_user ON battle_logs (id_user)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_created_at ON battle_logs (COALESCE(generated_at, published_at, submitted_at))"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_battleType_id ON battle_logs_search_summary (data ->> '$.meta.battleType.id')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_completionType ON battle_logs_search_summary (data ->> '$.meta.completionType')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_style_primary ON battle_logs_search_summary (data ->> '$.meta.style.primary.id')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_style_secondary ON battle_logs_search_summary (data ->> '$.meta.style.secondary.id')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_style_imperil ON battle_logs_search_summary (data ->> '$.meta.style.imperil')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_round_max ON battle_logs_search_summary (data ->> '$.meta.round.max')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_errors_parsing ON battle_logs_search_summary (data ->> '$.meta.errors.parsing')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_errors_inconsistentBattleTypes ON battle_logs_search_summary (data ->> '$.meta.errors.inconsistentBattleTypes')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_errors_missingStart ON battle_logs_search_summary (data ->> '$.meta.errors.missingStart')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_errors_missingEnd ON battle_logs_search_summary (data ->> '$.meta.errors.missingEnd')"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS battle_logs_search_summary_errors_dupes ON battle_logs_search_summary (data ->> '$.meta.errors.dupes')"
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
