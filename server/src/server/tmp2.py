from server.lib.battle_logs.battle_log_db import BlDb
from config.paths import DATA_DIR
import asyncio


async def main():
    db = await BlDb.connect()

    await db.execute(
        f"ATTACH DATABASE '{str(DATA_DIR / 'db.sqlite.bak/db.sqlite')}' AS old"
    )

    # await db.execute(
    #     """
    #     INSERT OR IGNORE INTO users (
    #         id,
    #         key,
    #         name,
    #         created_at
    #     )
    #     SELECT
    #         id,
    #         key,
    #         name,
    #         created_at
    #     FROM old.users
    #     """
    # )

    await db.execute(
        """
        INSERT OR REPLACE INTO logs (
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
            0
        FROM old.battle_logs
        """
    )

    r = await (await db.execute("SELECT COUNT(*) FROM logs")).fetchone()
    print(dict(r))

    # await db.execute(
    #     """
    #     INSERT OR IGNORE INTO events (id, data)
    #     SELECT id, data
    #     FROM old.battle_logs_events
    #     """
    # )

    # await db.execute(
    #     """
    #     INSERT OR IGNORE INTO details_summary (id, data)
    #     SELECT id, data
    #     FROM old.battle_logs_details_summary
    #     """
    # )

    # await db.execute(
    #     """
    #     INSERT OR IGNORE INTO search_summary (id, data)
    #     SELECT id, data
    #     FROM old.battle_logs_search_summary
    #     """
    # )

    await db.commit()
    await db.close()


asyncio.run(main())
