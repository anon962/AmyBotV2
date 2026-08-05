import traceback
from bot.lib.preview_cog.battle_log_preview import format_battle_log_preview
from server.utils.discord import paginate
import asyncio
import io
import re
import time
from dataclasses import dataclass
from typing import Any, ClassVar

import tomli
from discord import Embed, File, Message, Colour, RawReactionActionEvent
from discord.channel import DMChannel
from discord.ext import commands
from PIL import Image, ImageStat
import uuid

from config import SERVER_LOGGER
from config.paths import CONFIG_DIR
from bot.lib import types as types
from bot.lib.discord_watchers import DeleteWatcher, EditWatcher, DWatcher
from bot.lib.preview_cog.bounty_preview import (
    extract_bounty_links,
    fetch_bounty_page,
    format_bounty_preview,
    parse_bounty_page,
)
from bot.lib.preview_cog.equip_preview import (
    extract_equip_links,
    generate_equip_preview,
)
from bot.lib.preview_cog.thread_preview import (
    extract_thread_links,
    fetch_super_auction_info,
    fetch_thread,
    fetch_user_thumbnail,
    find_target_post,
    format_thread_preview,
    generate_thread_render,
    parse_thread,
)
from server.utils.misc import download_image

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bot.lib.amy_bot import AmyBot


LOGGER = SERVER_LOGGER.bind(tags=["discord_bot"])


@dataclass
class PreviewCog(commands.Cog):
    bot: "AmyBot"

    THREAD_FETCH_DELAY = 2
    BOUNTY_FETCH_DELAY = 2

    def __init__(self, bot, *args: Any) -> None:
        super().__init__(*args)

        self.bot = bot

        self.last_thread_fetch = 0
        self.last_bounty_fetch = 0

    @commands.Cog.listener()
    async def on_message(self, msg: Message):
        if msg.author.id == self.bot.user.id:  # type: ignore
            return

        await self.scan_equip_previews(msg)
        await self.scan_thread_previews(msg)
        await self.scan_bounty_previews(msg)
        await self.scan_battle_log_previews(msg)

    async def scan_equip_previews(self, msg: Message):
        links = extract_equip_links(msg.content)
        if not links:
            return

        # async with msg.channel.typing():
        if True:
            prefer_percentiles = False
            print(
                msg.author.id,
                isinstance(msg.channel, DMChannel),
                msg.author.id in self.bot.config.get("prefer_percent_users", []),
            )
            if isinstance(
                msg.channel, DMChannel
            ) and msg.author.id in self.bot.config.get("prefer_percent_users", []):
                prefer_percentiles = True

            equip_previews, has_fail = generate_equip_preview(
                links,
                prefer_percentiles=prefer_percentiles,
                blame=msg.author.name,
            )
            if has_fail:
                # await msg.add_reaction("❌")
                pass

            if not equip_previews:
                return

            pages = paginate("".join(equip_previews))
            resps = []
            for pg in pages:
                resp = await msg.channel.send(pg)
                resps.append(resp)

        self.bot.watcher_cog.register(
            await EditWatcher(
                msg.id, [resp.id for resp in resps], msg.channel.id, self.bot
            ).__ainit__()
        )
        self.bot.watcher_cog.register(
            await DeleteWatcher(
                msg.id, [resp.id for resp in resps], msg.channel.id, self.bot
            ).__ainit__()
        )

    async def scan_thread_previews(self, msg: Message):
        matches = extract_thread_links(msg.content)
        if not matches:
            return

        async with msg.channel.typing():
            try:
                has_fail = False
                for m in matches:
                    # Rate limit
                    delay, self.last_thread_fetch = _calc_delay(
                        self.last_thread_fetch, self.THREAD_FETCH_DELAY
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)

                    # Fetch thread
                    r = await fetch_thread(
                        m["tid"],
                        m["st"],
                        m["pid"],
                        find_post=m["find_post"],
                    )
                    if not r:
                        has_fail = True
                        continue

                    # Parse thread
                    soup, url = r
                    thread = parse_thread(soup)

                    target: dict | None = find_target_post(thread, m["pid"])
                    if not target:
                        target = dict(
                            index=0,
                            post=thread["posts"][0],
                        )

                    auction_info = None
                    if (
                        "auction" in thread["title"].lower()
                        and target["post"]["index"] == 0
                        and target["post"]["author"]["name"] == "Superlatanium"
                    ):
                        try:
                            auction_info = await fetch_super_auction_info(
                                self.bot.api_url, m["tid"]
                            )
                        except Exception:
                            LOGGER.exception("Preview for super auction failed")

                    # Send
                    thumbnail_cached = await fetch_user_thumbnail(
                        target["post"]["author"]["uid"],
                        from_cache=True,
                    )
                    embed_kwargs = dict(
                        thread=thread,
                        pid=m["pid"],
                        url=url,
                        auction_info=auction_info,
                        is_expanded=m["is_expanded"],
                        thumbnail_im=(
                            thumbnail_cached["im"] if thumbnail_cached else None
                        ),
                        ims=[],
                        force_mini=False,
                        color=thumbnail_cached["color"] if thumbnail_cached else None,
                    )
                    embed, to_attach = generate_thread_embed(**embed_kwargs)
                    resp = await msg.channel.send(embed=embed, files=to_attach)  # type: ignore
                    # if to_attach:
                    #     await resp.add_files(*to_attach)
                    #     await resp.edit(embed=embed)

                    # Add thumbnail
                    if not auction_info:
                        thumbnail = await fetch_user_thumbnail(
                            target["post"]["author"]["uid"],
                            from_cache=False,
                        )
                        if thumbnail:
                            embed_kwargs["thumbnail_im"] = thumbnail["im"]
                            embed_kwargs["color"] = thumbnail["color"]

                    # Images from post body
                    ims = []
                    # print(target["post"]["img_urls"][:4])
                    ims = [
                        im
                        for im in await asyncio.gather(
                            *[
                                download_image(url)
                                for url in target["post"]["img_urls"][:4]
                                if not any(
                                    re.search(patt, url, re.IGNORECASE)
                                    for patt in [
                                        r"^https://reasoningtheory.net/update.png$",
                                        r"^https://reasoningtheory.net/spacer.png$",
                                    ]
                                )
                            ],
                            return_exceptions=True,
                        )
                    ]

                    has_im_update = False
                    for im in ims:
                        if isinstance(im, Image.Image):
                            if im.size[0] < im.size[1]:
                                im = im.convert("RGBA")
                                stat = ImageStat.Stat(im)
                                avg_color = list(int(x) for x in stat.mean)
                                avg_color[3] = 20
                                avg_color = tuple(avg_color)

                                new_width = im.size[0] * 3
                                resized = Image.new("RGBA", (new_width, im.size[1]))
                                resized.paste(
                                    avg_color,
                                    (0, 0, new_width, im.size[1]),
                                )

                                padding = new_width - im.size[0]
                                resized.paste(im, (padding // 2, 0))

                                im = resized
                            embed_kwargs["ims"].append(im)
                            has_im_update = True

                    embed, to_attach = generate_thread_embed(**embed_kwargs)
                    if to_attach and has_im_update:
                        await resp.add_files(*to_attach)
                        await resp.edit(embed=embed)

                    self.bot.watcher_cog.register(
                        await EmbedWatcher(
                            message=resp,
                            bot=self.bot,
                            embed_kwargs=embed_kwargs,
                            author_id=msg.author.id,
                        ).__ainit__()
                    )
                    self.bot.watcher_cog.register(
                        await DeleteWatcher(
                            trigger=msg.id,
                            responses=[resp.id],
                            channel=msg.channel.id,
                            bot=self.bot,
                        ).__ainit__()
                    )

                # Notify error
                if has_fail:
                    # await msg.add_reaction("❌")
                    pass
            except Exception:
                SERVER_LOGGER.exception("")
                # await msg.add_reaction("❌")
                pass

    async def scan_bounty_previews(self, msg: Message):
        links = extract_bounty_links(msg.content)
        if not links:
            return

        config = tomli.loads((CONFIG_DIR / "preview_config.toml").read_text())

        has_fail = False
        async with msg.channel.typing():
            for l in links:
                # Rate limit
                delay, self.last_bounty_fetch = _calc_delay(
                    self.last_bounty_fetch, self.BOUNTY_FETCH_DELAY
                )
                if delay > 0:
                    await asyncio.sleep(delay)

                # Fetch bounty
                soup, url = await fetch_bounty_page(l["bid"])
                if not soup:
                    continue

                # Format embed text
                try:
                    bounty = parse_bounty_page(soup)
                    title, body = format_bounty_preview(
                        config,
                        bounty,
                        l["is_expanded"],
                    )
                except Exception:
                    has_fail = True
                    LOGGER.exception("Bounty preview failed")
                    continue

                embed = Embed(
                    title=title,
                    description=body,
                    url=url,
                )

                # Send
                resp = await msg.channel.send(embed=embed)  # type: ignore

                # Add thumbnail
                file = None
                uid = bounty["headers"].get("author", dict()).get("uid", None)
                if uid:
                    thumbnail = await fetch_user_thumbnail(uid)
                    if thumbnail:
                        file = _get_thumbnail_file(thumbnail["im"])
                        await resp.add_files(file)

                        file.seek(0)
                        attachment = File(file, uuid.uuid4().hex[:5] + ".png")

                        embed.set_thumbnail(url=f"attachment://{attachment.filename}")
                        await resp.edit(embed=embed)

            # Notify error
            if has_fail:
                # await msg.add_reaction("❌")
                pass

            # async def scan_battle_log_previews(self, msg: Message):
            #     try:
            #         ids = re.findall(r"hvdata.gisadan.dev/logs/([^\s]+)", msg.content)
            #         if not ids:
            #             return

            #         async with msg.channel.typing():
            #             previews = []
            #             for id in ids:
            #                 previews.append(
            #                     await format_battle_log_preview(
            #                         "https://hvdata.gisadan.dev/battle_logs/" + id
            #                     )
            #                 )

            #             pages = paginate("".join(previews))
            #             resps = []
            #             for pg in pages:
            #                 resp = await msg.channel.send(pg)
            #                 resps.append(resp)

            #             self.bot.watcher_cog.register(
            #                 await EditWatcher(
            #                     msg.id, [resp.id for resp in resps], msg.channel.id, self.bot
            #                 ).__ainit__()
            #             )
            #             self.bot.watcher_cog.register(
            #                 await DeleteWatcher(
            #                     msg.id, [resp.id for resp in resps], msg.channel.id, self.bot
            #                 ).__ainit__()
            #             )
            #     except Exception:
            #         traceback.print_exc()
            await msg.add_reaction("❌")
            pass

    async def scan_battle_log_previews(self, msg: Message):
        try:
            ms = re.findall(
                r"(?<!\S)(?!<)\S*hvdata.gisadan.dev/logs/([^\s]+)", msg.content
            )
            ids = [m for m in ms]
            if not ids:
                return

            async with msg.channel.typing():
                previews = []
                for id in ids:
                    im, info = await format_battle_log_preview(id)
                    buf = _get_thumbnail_file(im)
                    buf.seek(0)
                    file = File(buf, uuid.uuid4().hex[:5] + ".png")
                    previews.append(file)

                    embed = Embed(
                        title=f"{info['bt']} - {info['name']}",
                        url=f"https://hvdata.gisadan.dev/logs/{id}",
                        description=f"""
Style: {info['style']}
Turns: {info['turns']}
 Date: {info['date']}
""".strip(),
                    )
                    embed.set_thumbnail(url=f"attachment://{previews[0].filename}")
                    resp = await msg.channel.send(embed=embed, files=[previews[0]])
                    # resp = await msg.channel.send(files=previews)

                    self.bot.watcher_cog.register(
                        await EditWatcher(
                            msg.id,
                            [resp.id],
                            msg.channel.id,
                            self.bot,
                        ).__ainit__()
                    )
                    self.bot.watcher_cog.register(
                        await DeleteWatcher(
                            msg.id,
                            [resp.id],
                            msg.channel.id,
                            self.bot,
                        ).__ainit__()
                    )
        except Exception:
            traceback.print_exc()
            # await msg.add_reaction("❌")
            pass

    def __hash__(self) -> int:
        return self.__class__.__name__.__hash__()


def _calc_delay(last_fetch: float, min_delay: float):
    # Rate limit
    next_fetch = last_fetch + min_delay
    now = time.time()

    last_fetch_update = max(next_fetch, now)

    delay = 0
    if next_fetch > now:
        delay = next_fetch - now

    if delay:
        LOGGER.info(f"Delaying by {delay}")

    return delay, last_fetch_update


def _get_thumbnail_file(im: Image.Image):
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf


class MoreWatcher(DWatcher):
    chunk_size: ClassVar[int] = 10

    def __init__(self, channel: int, bot: "AmyBot", remaining_pages: list[str]) -> None:
        super().__init__(bot=bot, channel=channel)
        self.remaining_pages = remaining_pages

        for w in self.cog.watchers:
            if isinstance(w, MoreWatcher) and w.channel == self.channel:
                self.cog.unregister(w)

    async def on_create(self, ctx: Message) -> None:
        is_channel = ctx.channel.id == self.channel
        is_trigger = ctx.content.lower().startswith(f"{self.bot.config['prefix']}more")
        if is_channel and is_trigger:
            SERVER_LOGGER.debug(
                f"Showing {min(self.chunk_size, len(self.remaining_pages))} more pages in {self.channel}"
            )

            pgs = self.remaining_pages[: self.chunk_size]
            for pg in pgs:
                await ctx.channel.send(pg)
                self.remaining_pages.remove(pg)

            if self.remaining_pages:
                await ctx.channel.send(
                    f"{len(self.remaining_pages)} pages remaining. Use !more to see the rest."
                )
            else:
                self.cog.unregister(self)


class EmbedWatcher(DWatcher):
    def __init__(self, message, bot: "AmyBot", embed_kwargs: dict, author_id) -> None:
        super().__init__(
            bot=bot,
            message=message.id,
        )

        self.author_id = author_id
        self.full_message = message
        self.embed_kwargs = embed_kwargs
        self.is_mini = False
        self.hide_image = False

    async def __ainit__(self):
        await super().__ainit__()

        await self.full_message.add_reaction("🤏")
        await self.full_message.add_reaction("🗑️")

        return self

    async def on_reaction_add(self, ctx: "RawReactionActionEvent") -> None:
        if ctx.user_id == self.bot.user.id:
            return

        if ctx.emoji.name == "🤏":
            self.is_mini = True
            await self.render()
        elif ctx.emoji.name == "🗑️" and ctx.user_id == self.author_id:
            await self.full_message.delete()
            self.cog.unregister(self)

    async def on_reaction_remove(self, ctx: "RawReactionActionEvent") -> None:
        if ctx.user_id == self.bot.user.id:
            return

        if ctx.emoji.name == "🤏":
            self.is_mini = False
            await self.render()

    async def render(self):
        ek = dict(**self.embed_kwargs)
        ek["force_mini"] = self.is_mini
        if self.is_mini:
            ek["thumbnail_im"] = None
            ek["ims"] = []

        embed, to_attach = generate_thread_embed(**ek)
        await self.full_message.edit(embed=embed)

        if to_attach:
            await self.full_message.add_files(*to_attach)
        else:
            await self.full_message.remove_attachments()


def generate_thread_embed(
    thread: dict,
    pid: int,
    url: str,
    auction_info: dict | None,
    is_expanded: bool,
    thumbnail_im,
    ims: list,
    force_mini: bool,
    color: tuple | None = None,
):
    if auction_info:
        thumbnail_im = None

    to_attach = []

    discord_color = Colour.from_rgb(*color) if color else None

    if not ims or force_mini or True:
        parts, meta = format_thread_preview(
            thread,
            is_expanded=is_expanded,
            target_pid=pid,
            auction_info=auction_info if not force_mini else None,
            is_miniature=force_mini,
        )

        embed = Embed(
            title=parts["title"],
            description=(
                parts["sub_title"]
                + f"\n```fix\n{parts['body']}\n```"
                + parts["auction_body"]
                + "\n"
                + parts["footer"]
            ),
            url=url,
            color=discord_color,
        )

        if thumbnail_im:
            buf = _get_thumbnail_file(thumbnail_im)
            buf.seek(0)
            attachment = File(buf, uuid.uuid4().hex[:5] + ".png")
            embed.set_thumbnail(url=f"attachment://{attachment.filename}")
            to_attach.append(attachment)
    else:
        title, render_im, footer = generate_thread_render(
            thread=thread,
            is_expanded=is_expanded,
            target_pid=pid,
            is_miniature=False,  # force_mini,
            thumbnail=thumbnail_im,
            bg=ims[0],
        )

        embed = Embed(
            title=title,
            url=url,
            color=discord_color,
        )
        embed.set_footer(text=footer)

        buf = _get_thumbnail_file(render_im)
        buf.seek(0)
        attachment = File(buf, uuid.uuid4().hex[:5] + ".png")
        embed.set_image(url=f"attachment://{attachment.filename}")
        to_attach.append(attachment)

    return embed, to_attach
