import asyncio
import uvloop
from uvicorn import Config, Server

from server.lib.app import (
    app,
    create_name_dictionary_task,
    create_range_update_task,
    create_scan_auction_task,
    create_price_update_task,
)

if __name__ == "__main__":
    asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
    loop = asyncio.new_event_loop()

    loop.create_task(create_range_update_task())
    loop.create_task(create_name_dictionary_task())
    loop.create_task(create_scan_auction_task())
    loop.create_task(create_price_update_task())

    server = Server(
        config=Config(
            app=app,
            loop=loop,  # type: ignore
            host="0.0.0.0",
            port=4545,
            # port=4546,  # @DEBUG
            workers=1,
            forwarded_allow_ips=["*"],
        )
    )

    loop.run_until_complete(server.serve())
