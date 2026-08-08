import asyncio
import datetime
import json
from sqlite3 import Connection
from typing import Optional

from fastapi import Depends, HTTPException, APIRouter
from Levenshtein import distance

from server.lib import (
    equip_parser,
    infer_equip_stats,
    SERVER_LOGGER,
)
from server.lib.equip_parser import fetch_equip_html
from server.lib.db import Db, init_db, insert_metadata, select_metadata
from server.utils.sql import WhereBuilder

HV_FETCH_DELAY_SECONDS = 0.5
RANGE_FETCH_DELAY_SECONDS = 86400 * 3
AUCTION_FETCH_DELAY_SECONDS = 86400 * 3
NAME_UPDATE_DELAY = 86400 * 1

auction_router = APIRouter()

EXPORTED_TABLES = ['super_auctions', 'super_equips', 'super_mats', 'super_fails', 'kedama_auctions' ,'kedama_equips', 'kedama_mats', 'kedama_fails_item', 'lottery_weapon', 'lottery_armor', 'equips']  # fmt: skip


@auction_router.get("/super/search_equips")
def get_super_equips(
    name: Optional[str] = None,
    min_date: Optional[float] = None,
    max_date: Optional[float] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    seller: Optional[str] = None,
    seller_partial: Optional[str] = None,
    buyer: Optional[str] = None,
    buyer_partial: Optional[str] = None,
    complete: Optional[bool] = None,
    id_auction: Optional[str] = None,
    db: Connection = Depends(init_db),
):
    """Search for items sold at a Super auction

    The equip name and user name can be a comma separated list (eg "peerl,oak,heimd" instead of "Peerless Oak Staff of Heimdall")
    """

    where_builder = WhereBuilder("AND")

    # Create name filters
    #   eg "name=peer,waki" should match "Peerless * Wakizashi of the *"
    if name is not None:
        fragments = [x.strip() for x in name.split(",")]
        for fragment in fragments:
            where_builder.add("name LIKE ?", f"%{fragment}%")

    # Create date filters (utc)
    #   eg "min_date=1546300800" should match items sold on / after Jan 1, 2019
    if min_date is not None and max_date is not None and max_date < min_date:
        raise HTTPException(
            400, detail=f"min_date > max_date ({min_date} > {max_date})"
        )
    if min_date is not None:
        where_builder.add("sa.end_time >= ?", min_date)
    if max_date is not None:
        where_builder.add("sa.end_time <= ?", max_date)

    # Create price filters
    #   eg "max_price=1000" should match items sold for <=1000c
    if min_price is not None and max_price is not None and max_price < min_price:
        raise HTTPException(
            400, detail=f"min_price > max_price ({min_price} > {max_price})"
        )
    if min_price is not None:
        where_builder.add("se.price >= ?", min_price)
    if max_price is not None:
        wb = WhereBuilder("OR")
        wb.add("se.price <= ?", max_price)
        wb.add("se.price IS NULL", None)
        where_builder.add_builder(wb)

    # Create buyer filters
    if buyer is not None:
        # Exact match
        where_builder.add("buyer = ?", buyer)
    elif buyer_partial is not None:
        # Partial match
        fragments = [x.strip() for x in buyer_partial.split(",")]
        for fragment in fragments:
            where_builder.add("buyer LIKE ?", f"%{fragment}%")

    # Create seller filters
    if seller is not None:
        # Exact match
        where_builder.add("seller = ?", seller)
    elif seller_partial is not None:
        # Partial match
        fragments = [x.strip() for x in seller_partial.split(",")]
        for fragment in fragments:
            where_builder.add("seller LIKE ?", f"%{fragment}%")

    # Create completion filter
    if complete is not None:
        where_builder.add("sa.is_complete = ?", int(complete))

    # Auciton filter
    if id_auction is not None:
        where_builder.add("sa.id = ?", id_auction)

    # Query DB
    with db:
        where, data = where_builder.print()
        query = f"""
            SELECT se.*, sa.end_time as sa_end_time, sa.is_complete as sa_is_complete, sa.title as sa_title, sa.id as sa_id
            FROM super_equips as se INNER JOIN super_auctions as sa
            ON sa.id = se.id_auction
            {where}
            """
        SERVER_LOGGER.trace(f"Search super equips {query} {data}")
        rows = db.execute(query, data).fetchall()

    # Massage data structure
    result = [dict(row) for row in rows]
    for r in result:
        # Move joined cols into dict
        r["auction"] = dict(
            id=r["sa_id"],
            end_time=r["sa_end_time"],
            is_complete=r["sa_is_complete"],
            title=r["sa_title"],
        )
        for k in list(r.keys()):
            if k.startswith("sa_"):
                del r[k]

        # Stats col contains json
        r["stats"] = json.loads(r["stats"])

    # Return
    return result


@auction_router.get("/kedama/search_equips")
def get_kedama_equips(
    name: Optional[str] = None,
    min_date: Optional[float] = None,
    max_date: Optional[float] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    seller: Optional[str] = None,
    seller_partial: Optional[str] = None,
    buyer: Optional[str] = None,
    buyer_partial: Optional[str] = None,
    id_auction: Optional[str] = None,
    db: Connection = Depends(init_db),
):
    """Search for items sold at a Kedama auction

    The equip name and user name can be a comma separated list (eg "peerl,oak,heimd" instead of "Peerless Oak Staff of Heimdall")
    """

    where_builder = WhereBuilder("AND")

    # Create name filters
    #   eg "name=peer,waki" should match "Peerless * Wakizashi of the *"
    if name is not None:
        fragments = [x.strip() for x in name.split(",")]
        for fragment in fragments:
            where_builder.add("name LIKE ?", f"%{fragment}%")

    # Create date filters (utc)
    #   eg "min_date=1546300800" should match items sold on / after Jan 1, 2019
    if min_date is not None and max_date is not None and max_date < min_date:
        raise HTTPException(
            400, detail=f"min_date > max_date ({min_date} > {max_date})"
        )
    if min_date is not None:
        where_builder.add("list.start_time >= ?", min_date)
    if max_date is not None:
        where_builder.add("list.start_time <= ?", max_date)

    # Create price filters
    #   eg "max_price=1000" should match items sold for <=1000c
    if min_price is not None and max_price is not None and max_price < min_price:
        raise HTTPException(
            400, detail=f"min_price > max_price ({min_price} > {max_price})"
        )
    if min_price is not None:
        where_builder.add("equip.price >= ?", min_price)
    if max_price is not None:
        wb = WhereBuilder("OR")
        wb.add("equip.price <= ?", max_price)
        wb.add("equip.price IS NULL", None)
        where_builder.add_builder(wb)

    # Create buyer filters
    if buyer is not None:
        # Exact match
        where_builder.add("buyer = ?", buyer)
    elif buyer_partial is not None:
        # Partial match
        fragments = [x.strip() for x in buyer_partial.split(",")]
        for fragment in fragments:
            where_builder.add("buyer LIKE ?", f"%{fragment}%")

    # Create seller filters
    if seller is not None:
        # Exact match
        where_builder.add("seller = ?", seller)
    elif seller_partial is not None:
        # Partial match
        fragments = [x.strip() for x in seller_partial.split(",")]
        for fragment in fragments:
            where_builder.add("seller LIKE ?", f"%{fragment}%")

    # Auciton filter
    if id_auction is not None:
        where_builder.add("list.id = ?", id_auction)

    # Query DB
    with db:
        where, data = where_builder.print()
        query = f"""
            SELECT 
                equip.*,
                list.start_time as list_start_time,
                list.title as list_title,
                list.title_short as list_title_short,
                list.id as list_id
            FROM kedama_equips as equip INNER JOIN kedama_auctions as list
            ON list.id = equip.id_auction
            {where}
            """
        SERVER_LOGGER.trace(f"Search kedama equips {query} {data}")
        rows = db.execute(query, data).fetchall()

    # Massage data structure
    result = [dict(row) for row in rows]
    for r in result:
        # Move joined cols into dict
        r["auction"] = dict()
        for k in list(r.keys()):
            if k.startswith("list_"):
                r["auction"][k.replace("list_", "")] = r[k]
                del r[k]

        # Stats col contains json
        r["stats"] = json.loads(r["stats"])

    # Return
    return result


@auction_router.get("/sirius/search_equips")
def get_sirius_equips(
    name: Optional[str] = None,
    min_date: Optional[float] = None,
    max_date: Optional[float] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    seller: Optional[str] = None,
    seller_partial: Optional[str] = None,
    buyer: Optional[str] = None,
    buyer_partial: Optional[str] = None,
    complete: Optional[bool] = None,
    id_auction: Optional[str] = None,
    db: Connection = Depends(init_db),
):
    """Search for items sold at SIRIUSs' auction

    The equip name and user name can be a comma separated list (eg "peerl,oak,heimd" instead of "Peerless Oak Staff of Heimdall")
    """

    where_builder = WhereBuilder("AND")

    # Create name filters
    #   eg "name=peer,waki" should match "Peerless * Wakizashi of the *"
    if name is not None:
        fragments = [x.strip() for x in name.split(",")]
        for fragment in fragments:
            where_builder.add("eq.name LIKE ?", f"%{fragment}%")

    # Create date filters (utc)
    #   eg "min_date=1546300800" should match items sold on / after Jan 1, 2019
    if min_date is not None and max_date is not None and max_date < min_date:
        raise HTTPException(
            400, detail=f"a.min_date > a.max_date ({min_date} > {max_date})"
        )
    if min_date is not None:
        where_builder.add("a.start_time >= ?", min_date)
    if max_date is not None:
        where_builder.add("a.end_time <= ?", max_date)

    # Create price filters
    #   eg "max_price=1000" should match items sold for <=1000c
    if min_price is not None and max_price is not None and max_price < min_price:
        raise HTTPException(
            400, detail=f"min_price > max_price ({min_price} > {max_price})"
        )
    if min_price is not None:
        where_builder.add("eq.price >= ?", min_price)
    if max_price is not None:
        wb = WhereBuilder("OR")
        wb.add("eq.price <= ?", max_price)
        wb.add("eq.price IS NULL", None)
        where_builder.add_builder(wb)

    # Create buyer filters
    if buyer is not None:
        # Exact match
        where_builder.add("eq.buyer = ?", buyer)
    elif buyer_partial is not None:
        # Partial match
        fragments = [x.strip() for x in buyer_partial.split(",")]
        for fragment in fragments:
            where_builder.add("eq.buyer LIKE ?", f"%{fragment}%")

    # Create seller filters
    if seller is not None:
        # Exact match
        where_builder.add("s.name = ?", seller)
    elif seller_partial is not None:
        # Partial match
        fragments = [x.strip() for x in seller_partial.split(",")]
        for fragment in fragments:
            where_builder.add("s.name LIKE ?", f"%{fragment}%")

    # Create completion filter
    if complete is not None:
        where_builder.add("a.is_complete = ?", int(complete))

    # Auciton filter
    if id_auction is not None:
        where_builder.add("a.id = ?", id_auction)

    # Query DB
    with db:
        where, data = where_builder.print()
        query = f"""
            SELECT
                eq.*,
                s.name seller,
                s.uid seller_uid,
                a.is_complete as a_is_complete,
                a.title as a_title,
                a.title_short as a_title_short,
                a.start_time as a_start_time,
                a.id as a_id
            FROM sirius_equips eq
            INNER JOIN sirius_auctions a
                ON a.id = eq.id_auction
            INNER JOIN sirius_equips_seller s
                ON s.id = eq.id
                AND s.id_auction = a.id
            {where}
            """
        SERVER_LOGGER.trace(f"Search super equips {query} {data}")
        rows = db.execute(query, data).fetchall()

    # Massage data structure
    result = [dict(row) for row in rows]
    for r in result:
        # Move joined cols into dict
        r["auction"] = dict(
            id=r["a_id"],
            is_complete=r["a_is_complete"],
            title=r["a_title"],
            title_short=r["a_title_short"],
            start_time=r["a_start_time"],
        )
        for k in list(r.keys()):
            if k.startswith("a_"):
                del r[k]

        # Stats col contains json
        r["stats"] = json.loads(r["stats"])

    # Return
    return result


@auction_router.get("/misc/search_equips")
def get_misc_equips(
    name: Optional[str] = None,
    min_date: Optional[float] = None,
    max_date: Optional[float] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    seller: Optional[str] = None,
    seller_partial: Optional[str] = None,
    buyer: Optional[str] = None,
    buyer_partial: Optional[str] = None,
    id_auction: Optional[str] = None,
    db: Connection = Depends(init_db),
):
    where_builder = WhereBuilder("AND")

    # Create name filters
    #   eg "name=peer,waki" should match "Peerless * Wakizashi of the *"
    if name is not None:
        fragments = [x.strip() for x in name.split(",")]
        for fragment in fragments:
            where_builder.add("eq.name LIKE ?", f"%{fragment}%")

    # Create date filters (utc)
    #   eg "min_date=1546300800" should match items sold on / after Jan 1, 2019
    if min_date is not None and max_date is not None and max_date < min_date:
        raise HTTPException(
            400, detail=f"a.min_date > a.max_date ({min_date} > {max_date})"
        )
    if min_date is not None:
        where_builder.add("a.start_time >= ?", min_date)
    if max_date is not None:
        where_builder.add("a.end_time <= ?", max_date)

    # Create price filters
    #   eg "max_price=1000" should match items sold for <=1000c
    if min_price is not None and max_price is not None and max_price < min_price:
        raise HTTPException(
            400, detail=f"min_price > max_price ({min_price} > {max_price})"
        )
    if min_price is not None:
        where_builder.add("eq.price >= ?", min_price)
    if max_price is not None:
        wb = WhereBuilder("OR")
        wb.add("eq.price <= ?", max_price)
        wb.add("eq.price IS NULL", None)
        where_builder.add_builder(wb)

    # Create buyer filters
    if buyer is not None:
        # Exact match
        where_builder.add("eq.buyer = ?", buyer)
    elif buyer_partial is not None:
        # Partial match
        fragments = [x.strip() for x in buyer_partial.split(",")]
        for fragment in fragments:
            where_builder.add("eq.buyer LIKE ?", f"%{fragment}%")

    # Create seller filters
    if seller is not None:
        # Exact match
        where_builder.add("s.name = ?", seller)
    elif seller_partial is not None:
        # Partial match
        fragments = [x.strip() for x in seller_partial.split(",")]
        for fragment in fragments:
            where_builder.add("s.name LIKE ?", f"%{fragment}%")

    # Auciton filter
    if id_auction is not None:
        where_builder.add("a.id = ?", id_auction)

    # Query DB
    with db:
        where, data = where_builder.print()
        query = f"""
            SELECT
                eq.*,
                s.name seller,
                s.uid seller_uid,
                a.title as a_title,
                a.title_short as a_title_short,
                a.start_time as a_start_time,
                a.id as a_id,
                a.type as a_type,
                a.type_value as a_type_value
            FROM misc_equips eq
            INNER JOIN misc_auctions a
                ON a.id = eq.id_auction
            INNER JOIN misc_equips_seller s
                ON s.id = eq.id
                AND s.id_auction = a.id
            {where}
            """
        SERVER_LOGGER.trace(f"Search super equips {query} {data}")
        rows = db.execute(query, data).fetchall()

    # Massage data structure
    result = [dict(row) for row in rows]
    for r in result:
        for k in list(r.keys()):
            if k.startswith("a_"):
                r["auction"][k.replace("a_", "")] = r[k]
                del r[k]

        # Stats col contains json
        r["stats"] = json.loads(r["stats"])

    # Return
    return result


db_lock = asyncio.Lock()


@auction_router.get("/equip")
async def get_equip(
    eid: int,
    key: str,
    is_isekai: bool = False,
    prefer_cache: bool = False,
):
    async with db_lock:
        db = init_db()

        data = None
        if prefer_cache:
            r = db.execute(
                """
                SELECT data FROM equips
                WHERE
                    1
                    AND id = ?
                    AND key = ?
                    AND is_isekai = ?
                    AND updated_at > ?
                """,
                [
                    eid,
                    key,
                    int(is_isekai),
                    (datetime.datetime.now() - datetime.timedelta(days=7)).isoformat(),
                ],
            ).fetchone()
            if r:
                data = json.loads(r["data"])

        if not data:
            with db:
                last_fetch = select_metadata(db, "last_hv_fetch")
                now = datetime.datetime.now()

                if last_fetch:
                    last_fetch = datetime.datetime.fromisoformat(last_fetch)
                    next_fetch = last_fetch + datetime.timedelta(
                        seconds=HV_FETCH_DELAY_SECONDS
                    )

                    if now < next_fetch:
                        insert_metadata(db, "last_hv_fetch", next_fetch.isoformat())

                        delay = (next_fetch - now).seconds
                        await asyncio.sleep(delay)
                    else:
                        insert_metadata(db, "last_hv_fetch", now.isoformat())
                else:
                    insert_metadata(db, "last_hv_fetch", now.isoformat())

                resp = fetch_equip_html(eid, key, is_isekai)
                if resp.status_code != 200:
                    raise HTTPException(resp.status_code)
                elif "No such equip" in resp.text:
                    raise HTTPException(404)
                elif "Nope" in resp.text:
                    raise HTTPException(404)

                db.execute(
                    """
                    INSERT INTO equips_html (
                        id, key, is_isekai, created_at, html
                    ) VALUES (
                        ?, ?, ? ,?, ?
                    )
                    """,
                    [eid, key, int(is_isekai), now.isoformat(), resp.text],
                )

                if resp.text in ["Nope", "No such item"]:
                    raise HTTPException(404)

                data = equip_parser.parse_equip_html(resp.text, is_isekai=is_isekai)
                data["calculations"] = dict(
                    **infer_equip_stats.infer_equip_stats(data),
                )
                # LOGGER.info(json.dumps(data, indent=2))

                db.execute(
                    """
                    INSERT OR REPLACE INTO equips (
                        id, key, is_isekai, updated_at, data
                    ) VALUES (
                        ?, ?, ?, ?, ?
                    )
                    """,
                    [eid, key, int(is_isekai), now.isoformat(), json.dumps(data)],
                )

        data["eid"] = eid
        data["key"] = key
        return data


@auction_router.get("/spellcheck_equip")
async def spellcheck_equip(name: str):
    db = init_db()
    name_dict = {
        r["word"]: r["count"] for r in db.execute("SELECT word, count FROM equip_words")
    }

    words = name.split()
    correction = []
    fix_count = 0
    for w in words:
        # prefer title-cased variants
        w = w[0].upper() + w[1:]

        closest = min(name_dict.keys(), key=lambda k: distance(w, k))

        correction.append(closest)

        if w.lower() not in closest.lower():
            fix_count += 1

    return dict(
        name=" ".join(correction),
        correction_count=fix_count,
    )
