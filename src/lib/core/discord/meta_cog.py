import re
import traceback
import asyncio
from dataclasses import dataclass
from typing import Optional

import discord
from discord.ext import commands
from discord.ext.commands import Context

from lib.core.discord.checks import check_perms

from . import amy_bot


@dataclass
class MetaCog(commands.Cog):
    bot: "amy_bot.AmyBot"

    @commands.command(name="enable_slash_commands", hidden=True)
    @commands.check(check_perms("enable_slash_commands", explicit=True))
    async def enable_slash_commands(self, ctx: Context, guild_id: Optional[int]):
        guild = ctx.guild
        if guild_id:
            guild = discord.Object(id=guild_id)

        if guild:
            self.bot.tree.copy_global_to(guild=guild)
            await self.bot.tree.sync(guild=guild)
            await ctx.message.add_reaction("👍")

    @commands.command(name="disable_slash_commands", hidden=True)
    @commands.check(check_perms("disable_slash_commands", explicit=True))
    async def disable_slash_commands(self, ctx: Context, guild_id: Optional[int]):
        guild = ctx.guild
        if guild_id:
            guild = discord.Object(id=guild_id)

        if guild:
            self.bot.tree.clear_commands(guild=guild)
            await self.bot.tree.sync(guild=guild)
            await ctx.message.add_reaction("👍")

    @commands.command(name="ape", hidden=True)
    @commands.check(check_perms("ape", explicit=True))
    async def ape(self, ctx: Context):
        content = ctx.message.content

        cmd, gid, cid, msg = content.split(maxsplit=3)
        gid = int(gid)
        cid = int(cid)

        guild = self.bot.get_guild(gid)
        if not guild:
            raise Exception()

        ch = guild.get_channel(cid)
        if not isinstance(ch, discord.TextChannel):
            raise Exception()

        try:
            await ctx.message.delete()
        except Exception:
            pass

        resp = await ch.send(msg)
        await ctx.channel.send(resp.jump_url)

    @commands.command(name="aper", hidden=True)
    @commands.check(check_perms("ape", explicit=True))
    async def aper(self, ctx: Context):
        content = ctx.message.content

        cmd, gid, cid, mid, eids = content.split()
        gid = int(gid)
        cid = int(cid)
        mid = int(mid)

        guild = self.bot.get_guild(gid)
        if not guild:
            raise Exception()

        ch = guild.get_channel(cid)
        if not isinstance(ch, discord.TextChannel):
            raise Exception()

        m = ch.get_partial_message(mid)

        try:
            await ctx.message.delete()
        except Exception:
            pass

        for eid_raw in eids.split():
            emoji = None
            try:
                eid = int(eid_raw)
                emoji = self.bot.get_emoji(eid)
            except Exception:
                pass

            if not emoji:
                emoji = eid_raw

            try:
                await m.add_reaction(emoji)
            except Exception:
                traceback.print_exc()

    @commands.command(name="pin", hidden=True)
    @commands.check(check_perms("ape", explicit=True))
    async def pin(self, ctx: Context):
        content = ctx.message.content

        cmd, url = content.split(maxsplit=1)
        m = re.search(r"discord.com/channels/(\d+)/(\d+)/(\d+)", url)
        if not m:
            raise Exception()

        guild = self.bot.get_guild(int(m.group(1)))
        if not guild:
            raise Exception()

        ch = guild.get_channel(int(m.group(2)))
        if not isinstance(ch, discord.TextChannel):
            raise Exception()

        msg = ch.get_partial_message(int(m.group(3)))
        await msg.pin()

    @commands.command(name="react", hidden=True)
    @commands.check(check_perms("react", explicit=True))
    async def react(self, ctx: Context):
        content = ctx.message.content

        cmd, gid, cid, mid, emotes = content.split(maxsplit=4)
        gid = int(gid)
        cid = int(cid)
        mid = int(mid)

        def parse_emoji(text: str):
            try:
                return int(text)
            except Exception:
                return text

        eids = [parse_emoji(eid_or_text) for eid_or_text in emotes.split()]

        guild = self.bot.get_guild(gid)
        if not guild:
            raise Exception()

        ch = guild.get_channel(cid)
        if not isinstance(ch, discord.TextChannel):
            raise Exception()

        msg = ch.get_partial_message(mid)
        if not msg:
            raise Exception()

        try:
            await ctx.message.delete()
        except Exception:
            pass

        emotes = [
            (
                self.bot.get_emoji(eid_or_text)
                if isinstance(eid_or_text, int)
                else eid_or_text
            )
            for eid_or_text in eids
        ]
        emotes = [em for em in emotes if em]

        await asyncio.gather(
            *[msg.add_reaction(em) for em in emotes],
        )

    def __hash__(self) -> int:
        return self.__class__.__name__.__hash__()
