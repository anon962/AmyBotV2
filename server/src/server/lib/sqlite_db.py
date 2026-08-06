import json
import orjson
from typing import Any
from config.log import DB_LOG
import asyncio
import time
from abc import abstractmethod
from typing import (
    ClassVar,
    Self,
    TypedDict,
)

import aiosqlite

Db = aiosqlite.Connection


def _dict_row_factory(cursor: aiosqlite.Cursor, row: tuple) -> dict:
    fields = [col[0] for col in cursor.description]
    return dict(zip(fields, row))


class _SqliteDbHelpers:
    # pyrefly: ignore [invalid-annotation]
    async def select_by_id(
        self: Db,
        table: str,
        id,
        cols: list[str] | None = None,
    ):
        fields = ", ".join(cols) if cols else "*"
        cur = await self.execute(
            f"""
            SELECT {fields}
            FROM {table}
            WHERE id = :id
            """,
            {"id": id},
        )
        return await cur.fetchone()

    # pyrefly: ignore [invalid-annotation]
    async def upsert(
        self: Db,
        data: dict,
        table: str,
        cols: list[str] | None = None,
        conflict_cols: str | list[str] = "id",
        return_cols: list[str] | None = None,
    ):
        if cols is None:
            cols = list(data.keys())

        if isinstance(conflict_cols, str):
            conflict_cols = [conflict_cols]

        update_cols = [c for c in cols if c not in conflict_cols]

        col_list = ", ".join(cols)
        val_list = ", ".join(f":{c}" for c in cols)
        conflict_list = ", ".join(conflict_cols)

        if update_cols:
            updates = ", ".join(f"{c} = excluded.{c}" for c in update_cols)
            on_conflict = f"ON CONFLICT ({conflict_list}) DO UPDATE SET {updates}"
        else:
            on_conflict = f"ON CONFLICT ({conflict_list}) DO NOTHING"

        return_clause = f" RETURNING {', '.join(return_cols)}" if return_cols else ""

        stmt = f"""
            INSERT INTO {table} (
                {col_list}
            ) VALUES (
                {val_list}
            )
            {on_conflict}
            {return_clause}
            """

        cur = await self.execute(stmt, data)

        if return_cols:
            return await cur.fetchone()

    # pyrefly: ignore [invalid-annotation]
    async def upsert_bulk(
        self: Db,
        data: list[dict],
        table: str,
        cols: list[str] | None = None,
        conflict_cols: str | list[str] = "id",
    ):
        if not data:
            return

        if cols is None:
            cols = list(data[0].keys())

        if isinstance(conflict_cols, str):
            conflict_cols = [conflict_cols]

        update_cols = [c for c in cols if c not in conflict_cols]

        col_list = ", ".join(cols)
        val_list = ", ".join(f":{c}" for c in cols)
        conflict_list = ", ".join(conflict_cols)

        if update_cols:
            updates = ", ".join(f"{c} = excluded.{c}" for c in update_cols)
            on_conflict = f"ON CONFLICT ({conflict_list}) DO UPDATE SET {updates}"
        else:
            on_conflict = f"ON CONFLICT ({conflict_list}) DO NOTHING"

        stmt = f"""
            INSERT INTO {table} (
                {col_list}
            ) VALUES (
                {val_list}
            )
            {on_conflict}
            """

        await self.executemany(stmt, data)

    # pyrefly: ignore [invalid-annotation]
    async def insert(
        self: Db,
        data: dict,
        table: str,
        cols: list[str] | None = None,
        return_cols: list[str] | None = None,
    ):
        if cols is None:
            cols = list(data.keys())

        col_list = ", ".join(cols)
        val_list = ", ".join(f":{c}" for c in cols)
        return_clause = f" RETURNING {', '.join(return_cols)}" if return_cols else ""

        stmt = f"""
            INSERT INTO {table} (
                {col_list}
            ) VALUES (
                {val_list}
            )
            {return_clause}
            """

        cur = await self.execute(stmt, data)

        if return_cols:
            return await cur.fetchone()

    @classmethod
    # pyrefly: ignore [invalid-annotation]
    async def drop_tables(cls: "type[SqliteDb]", tables: list[str]):
        DB_LOG.info(f"Dropping tables {tables}")

        db = await cls.connect()

        for tbl in tables:
            await db.execute(f"DROP TABLE IF EXISTS {tbl}")
        await db.commit()

        await cls.ainit(db)

        return db

    @classmethod
    # pyrefly: ignore [invalid-annotation]
    async def acquire_locks(
        cls: "type[SqliteDb]",
        table: str,
        keys: list[str],
        timeout: float | None = None,
        poll_interval: float = 0.1,
    ) -> bool:
        db = await cls.connect()
        deadline = time.time() + timeout if timeout is not None else None

        while True:
            if deadline is None or time.time() >= deadline:
                return False

            all_acquired = True
            for key in keys:
                cur = await db.execute(
                    f"""
                    INSERT INTO {table} (
                        key, value
                    ) VALUES (
                        :key, 1
                    ) ON CONFLICT (key) DO NOTHING
                    RETURNING 1
                    """,
                    {"key": key},
                )
                r = await cur.fetchone()
                if r is None:
                    all_acquired = False
                    break

            if not all_acquired:
                await db.rollback()
                await asyncio.sleep(poll_interval)
                continue

            await db.commit()
            return True

    @classmethod
    # pyrefly: ignore [invalid-annotation]
    async def release_locks(
        cls: "type[SqliteDb]",
        table: str,
        keys: list[str],
    ) -> list[bool]:
        db = await cls.connect()

        results = []
        for key in keys:
            cur = await db.execute(
                f"DELETE FROM {table} WHERE key = :key",
                {"key": key},
            )
            await db.commit()
            results.append(cur.rowcount > 0)

        return results

    @classmethod
    # pyrefly: ignore [invalid-annotation]
    async def has_locks(
        cls: "type[SqliteDb]",
        table: str,
        keys: list[str],
    ) -> list[bool]:
        db = await cls.connect()

        results = []
        for key in keys:
            cur = await db.execute(
                f"SELECT 1 FROM {table} WHERE key = :key",
                {"key": key},
            )
            r = await cur.fetchone()
            results.append(r is not None)

        return results

    # pyrefly: ignore [invalid-annotation]
    async def select_one(
        self: Db,
        query: str,
        **values,
    ) -> dict | None:
        return await (
            await self.execute(
                query,
                values,
            )
        ).fetchone()

    # pyrefly: ignore [invalid-annotation]
    async def select_all(
        self: Db,
        query: str,
        **values,
    ) -> list[dict]:
        return await (
            await self.execute(
                query,
                values,
            )
        ).fetchall()

    # pyrefly: ignore [invalid-annotation]
    async def select_col(
        self: Db,
        col: str,
        query: str,
        **values,
    ) -> Any | None:
        r = await (
            await self.execute(
                query,
                values,
            )
        ).fetchone()

        if r:
            return r[col]
        else:
            return None

    # pyrefly: ignore [invalid-annotation]
    async def select_col_json(
        self: Db,
        col: str,
        query: str,
        with_orjson=False,
        **values,
    ) -> Any | None:
        r = await (
            await self.execute(
                query,
                values,
            )
        ).fetchone()

        if r:
            if with_orjson:
                return orjson.loads(r[col])
            else:
                return json.loads(r[col])
        else:
            return None


class SqliteDb(aiosqlite.Connection, _SqliteDbHelpers):
    db_path: ClassVar[str]
    _instance: ClassVar["SqliteDb | None"] = None

    @classmethod
    async def connect(
        cls,
        connect_kwargs: SqliteDbConnect | None = None,
    ) -> Self:
        conn = cls.__dict__.get("_instance")
        if conn is not None:
            return conn

        connect_kwargs_resolved = cls._default_connect_kwargs()
        if connect_kwargs:
            connect_kwargs_resolved.update(**connect_kwargs)

        conn = await aiosqlite.connect(
            cls.db_path,
            **connect_kwargs_resolved,
        )
        conn.__class__ = cls
        await cls.ainit(conn)

        cls._instance = conn

        return conn

    @classmethod
    def _default_connect_kwargs(cls) -> SqliteDbConnect:
        return dict()

    @classmethod
    @abstractmethod
    async def ainit(cls, conn: "SqliteDb"):
        conn.row_factory = _dict_row_factory
        await conn.execute("PRAGMA foreign_keys = ON")
        # await conn.execute("PRAGMA journal_mode = WAL")
        await conn.execute("PRAGMA auto_vacuum = FULL")


class SqliteDbConnect(TypedDict, total=False):
    isolation_level: str | None
    timeout: float


class MetaHelpers:
    meta_table: ClassVar[str] = "meta"

    def __init_subclass__(
        cls,
        meta_table: str = "meta",
        **kwargs,
    ) -> None:
        super().__init_subclass__(**kwargs)
        cls.meta_table = meta_table

    @classmethod
    async def create_meta_table(cls, db: SqliteDb):
        await db.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {cls.meta_table} (
                key     TEXT    PRIMARY KEY,
                value   BLOB
            )
            """
        )

    # pyrefly: ignore [invalid-annotation]
    async def has_metadata(
        self: SqliteDb,
        key: str,
    ) -> str | None:
        r = await (
            await self.execute(
                f"""
                SELECT 1 FROM {self.meta_table}
                WHERE key = ?
                """,
                [key],
            )
        ).fetchone()

        return bool(r)

    # pyrefly: ignore [invalid-annotation]
    async def select_metadata(
        self: SqliteDb,
        key: str,
        default: Any | None = None,
    ) -> str | None:
        v = await self.select_col(
            "value",
            f"""
            SELECT value FROM {self.meta_table}
            WHERE key = :key
            """,
            key=key,
        )

        if v is not None:
            return v
        elif default:
            return default
        else:
            return None

    # pyrefly: ignore [invalid-annotation]
    async def select_metadata_json(
        self: SqliteDb,
        key: str,
        default: dict | None = None,
        with_orjson=False,
    ) -> str | None:
        v = await self.select_col_json(
            "value",
            f"""
            SELECT value FROM {self.meta_table}
            WHERE key = :key
            """,
            key=key,
            with_orjson=with_orjson,
        )

        if v is not None:
            return v
        elif default:
            return default
        else:
            return None

    # pyrefly: ignore [invalid-annotation]
    async def insert_metadata(
        self: SqliteDb,
        key: str,
        value: Any,
        with_orjson=False,
    ):
        await self.execute(
            f"""
            INSERT OR REPLACE INTO {self.meta_table} (
                key, value
            ) VALUES (
                :key, :value
            )
            """,
            dict(
                key=key,
                value=value if not with_orjson else orjson.dumps(value),
            ),
        )

    # pyrefly: ignore [invalid-annotation]
    async def delete_metadata(self: SqliteDb, key: str):
        await self.execute(
            f"""
            DELETE FROM {self.meta_table} 
            WHERE key = :key
            """,
            dict(
                key=key,
            ),
        )
