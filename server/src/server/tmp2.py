from config.paths import DATA_DIR
from server.lib.battle_logs.battle_log_db import BlDb
import asyncio


async def main():
    db = await BlDb.connect()

    await db.executescript(
        """
        CREATE TABLE logs_tmp (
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

        INSERT INTO logs_tmp (
            id,
            id_user,
            generated_at,
            submitted_at,
            published_at,
            hide_user,
            log,
            log_c,
            password,
            version
        )
        SELECT 
            id,
            id_user,
            generated_at,
            submitted_at,
            published_at,
            hide_user,
            log,
            log_c,
            password,
            1
        FROM logs;

        DROP TABLE logs;
        ALTER TABLE logs_tmp RENAME TO logs;
        """,
    )

    await db.close()


asyncio.run(main())
