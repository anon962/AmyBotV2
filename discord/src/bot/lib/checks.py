from typing import TYPE_CHECKING
from typing import Any, Callable

from discord import Interaction
from discord.ext.commands import Context

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bot.lib.amy_bot import AmyBot


def check_perms(command: str, explicit=False) -> Callable[[Context], bool]:
    def check(ctx: Context) -> bool:
        bot: "AmyBot" = ctx.bot

        if ctx.guild is None:
            return bot.perms_service.check(
                command=command,
                guild=0,
                user=ctx.author.id,
                explicit=explicit,
            )
        else:
            return bot.perms_service.check(
                command=command,
                guild=ctx.guild.id,
                user=ctx.author.id,
                channel=ctx.channel.id,
                explicit=explicit,
            )

    return check


def app_check_perms(command: str, explicit=False) -> Callable[[Interaction], bool]:
    def check(itn: Interaction) -> bool:
        bot: Any = itn._client
        if itn.guild is None:
            return bot.perms_service.check(
                command=command,
                guild=0,
                user=itn.user.id,
                explicit=explicit,
            )
        else:
            return bot.perms_service.check(
                command=command,
                guild=itn.guild.id,
                user=itn.user.id,
                channel=itn.channel_id,
                explicit=explicit,
            )

    return check
