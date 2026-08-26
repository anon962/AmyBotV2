from server.lib.sqlite_db import MetaHelpers
from config.paths import DATA_DIR
from server.lib.sqlite_db import SqliteDb


class _BlDbHelpers:
    pass


class BlDb(SqliteDb, _BlDbHelpers, MetaHelpers):
    db_path = DATA_DIR / "bl.sqlite"

    PARSER_VERSION = 2

    @classmethod
    async def ainit(cls, db: SqliteDb):
        await super().ainit(db)
        await super().create_meta_table(db)

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS logs (
                id              TEXT        NOT NULL,
                id_user         TEXT,

                generated_at    TEXT,
                submitted_at    TEXT        NOT NULL,
                published_at    TEXT,
                hide_user       INTEGER     NOT NULL,
                log             TEXT,
                log_c           BLOB,
                password        TEXT,
                version         INTEGER     NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id_user) REFERENCES users (id)
            ) STRICT;
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS game_version (
                id          TEXT        NOT NULL,
                version     INTEGER     NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES logs (id)
            ) STRICT;
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id          TEXT        NOT NULL,
                data        BLOB        NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES logs (id)
            ) STRICT;
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS details_summary (
                id          TEXT        NOT NULL,
                data        BLOB        NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES logs (id)
            ) STRICT;
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS search_summary (
                id          TEXT        NOT NULL,
                data        BLOB        NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES logs (id)
            ) STRICT;
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS monsters_summary (
                id          TEXT        NOT NULL,
                data        BLOB        NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES logs (id)
            ) STRICT;
            """
        )
        await db.execute(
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
        await db.execute("CREATE INDEX IF NOT EXISTS logs_id_user ON logs (id_user)")
        await db.execute("CREATE INDEX IF NOT EXISTS logs_version ON logs (version)")
        await db.execute(
            "CREATE INDEX IF NOT EXISTS logs_created_at ON logs (COALESCE(generated_at, published_at, submitted_at))"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS created_at ON logs (COALESCE(generated_at, published_at, submitted_at))"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_battleType_id ON search_summary (data ->> '$.meta.battleType.id')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_completionType ON search_summary (data ->> '$.meta.completionType')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_style_primary ON search_summary (data ->> '$.meta.style.primary')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_style_secondary ON search_summary (data ->> '$.meta.style.secondary')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_style_imperil ON search_summary (data ->> '$.meta.style.imperil')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_round_max ON search_summary (data ->> '$.meta.round.max')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_errors_parsing ON search_summary (data ->> '$.meta.errors.parsing')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_errors_inconsistentBattleTypes ON search_summary (data ->> '$.meta.errors.inconsistentBattleTypes')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_errors_missingStart ON search_summary (data ->> '$.meta.errors.missingStart')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_errors_missingEnd ON search_summary (data ->> '$.meta.errors.missingEnd')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_errors_dupes ON search_summary (data ->> '$.meta.errors.dupes')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_profit ON search_summary (data ->> '$.finances.profit')"
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS search_summary_turnCount ON search_summary (data ->> '$.meta.turnCount')"
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS global_summary_progress (
                id              TEXT        NOT NULL,
                monsters_done   INTEGER     NOT NULL,

                PRIMARY KEY (id),
                FOREIGN KEY (id) REFERENCES logs (id)
            ) STRICT;
            """
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS prices (
                id          INTEGER     PRIMARY KEY,
                created_at  TEXT        NOT NULL,
                data        BLOB        NOT NULL
            ) STRICT;
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS prices_created_at ON prices (created_at)"
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS prices_isekai (
                id          INTEGER     PRIMARY KEY,
                created_at  TEXT        NOT NULL,
                data        BLOB        NOT NULL
            ) STRICT;
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS prices_isekai_created_at ON prices_isekai (created_at)"
        )

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS monlab (
                id          INTEGER     PRIMARY KEY,
                created_at  TEXT        NOT NULL,
                data        BLOB        NOT NULL
            ) STRICT;
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS monlab_created_at ON monlab (created_at)"
        )
