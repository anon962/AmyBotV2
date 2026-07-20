import traceback
from discord.raw_models import RawReactionActionEvent
import json
from config.paths import DATA_DIR
from discord.ext import commands

RR_CONFIG = json.loads((DATA_DIR / "rr_603053441157169155.json").read_text())


class ReactionCog(commands.Cog):
    def __init__(self, bot, *args):
        super().__init__(*args)
        self.bot = bot

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: RawReactionActionEvent):
        for x in [self.add_rr_role]:
            await x(payload)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload):
        for x in [self.remove_rr_role]:
            await x(payload)

    async def add_rr_role(self, payload):
        if payload.user_id == self.bot.user.id:
            return

        return await self.handle_rr(payload, typ="add")

    async def remove_rr_role(self, payload):
        if payload.user_id == self.bot.user.id:
            return

        return await self.handle_rr(payload, typ="remove")

    async def handle_rr(self, payload, typ):
        # inits
        # ch_id = (payload.channel_id)
        m_id = payload.message_id

        if m_id != 757731449355894794:
            return

        # get role index
        try:
            ind = RR_CONFIG["emotes"].index(str(payload.emoji))
        except ValueError:
            return

        # get role
        role_id = RR_CONFIG["roles"][ind]
        guild = self.bot.get_guild(payload.guild_id)
        role = guild.get_role(role_id)
        member = guild.get_member(payload.user_id)

        # add role to member
        try:
            if typ == "add":
                await member.add_roles(role, reason=f"reaction role")
            elif typ == "remove":
                if role in member.roles:
                    await member.remove_roles(role, reason=f"reaction role")
            else:
                raise Exception(
                    f"Bad typ passed to handle_rr (expected 'add' or 'remove' but got '{typ}')"
                )

        except Exception:
            traceback.print_exc()

    # async def reaction_delete(self, payload):
    #     if payload.user_id == self.bot.user.id:
    #         return

    #     # inits
    #     channel = self.bot.get_channel(payload.channel_id)
    #     message = await channel.fetch_message(payload.message_id)

    #     # check emoji
    #     if (
    #         payload.emoji.is_unicode_emoji()
    #         and str(payload.emoji) == "💩"
    #     ):
    #         await message.delete()
    #         return True
