from typing import TYPE_CHECKING
from typing import Literal
import loguru
from loguru import logger
from myutils import TL, TimeLogState

from config import paths

if TYPE_CHECKING:
    from loguru import Logger


def _create_logger(filename: str, **kwargs) -> "Logger":
    logger.add(
        paths.LOG_DIR / f"{filename}.log",
        filter=lambda record: record["extra"].get("name") == filename,
        rotation="10 MB",
        compression="gz",
        level="DEBUG",
        retention=5,
        **kwargs,
    )
    return loguru.logger.bind(name=filename)


DB_LOG = _create_logger("db")
_TIME_LOG = _create_logger(
    "time",
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} - {message}",
)


def TIME_LOG(
    id: str,
    since: Literal["last", "init"] = "last",
) -> TimeLogState:
    return TL(
        id=id,
        since=since,
        cb=lambda x: _TIME_LOG.info(x),
    )


def init_logger():
    def main():
        logger.add(
            paths.LOG_DIR / "main.log",
            rotation="10 MB",
            compression="gz",
            filter=default_filter,
        )

        logger.add(
            paths.LOG_DIR / "server.log",
            rotation="10 MB",
            # compression="gz",
            filter=lambda record: "server" in record["extra"].get("tags", []),
            level="DEBUG",
        )

        logger.add(
            paths.LOG_DIR / "discord_bot.log",
            rotation="10 MB",
            compression="gz",
            filter=lambda record: "discord_bot" in record["extra"].get("tags", []),
            level="DEBUG",
        )

        logger.add(
            paths.LOG_DIR / "super.log",
            filter=lambda record: "super" in record["extra"].get("tags", []),
            level="TRACE",
        )

        logger.add(
            paths.LOG_DIR / "kedama.log",
            filter=lambda record: "kedama" in record["extra"].get("tags", []),
            level="DEBUG",
        )

        logger.add(
            paths.LOG_DIR / "lottery.log",
            filter=lambda record: "lottery" in record["extra"].get("tags", []),
            level="DEBUG",
        )

        logger.add(
            paths.LOG_DIR / "equip.log",
            filter=lambda record: "equip_parser" in record["extra"].get("tags", []),
            level="DEBUG",
        )

    def default_filter(record: "loguru.Record") -> bool:
        tags: list = record["extra"].get("tags", [])
        return "default" in tags or len(tags) == 0

    main()
