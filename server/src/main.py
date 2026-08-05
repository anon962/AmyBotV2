from server.lib.app_tasks import create_lottery_task
from server.lib.app_tasks import create_global_monsters_task
from server.lib.app_tasks import create_log_parser_task
import uvloop
from uvicorn import Config, Server

from server.lib.app import app
from server.lib.app_tasks import (
    create_name_dictionary_task,
    create_range_update_task,
    create_scan_auction_task,
    create_price_update_task,
)

if __name__ == "__main__":
    loop = uvloop.new_event_loop()

    loop.create_task(create_range_update_task())
    loop.create_task(create_name_dictionary_task())
    loop.create_task(create_scan_auction_task())
    loop.create_task(create_price_update_task())
    loop.create_task(create_log_parser_task(app.state))
    loop.create_task(create_global_monsters_task())
    loop.create_task(create_lottery_task())

    server = Server(
        config=Config(
            app=app,
            loop=loop,  # type: ignore
            host="0.0.0.0",
            port=4545,
            # port=4546,  # @DEBUG
            workers=1,
            forwarded_allow_ips=["*"],
            lifespan="on",
        )
    )

    loop.run_until_complete(server.serve())
