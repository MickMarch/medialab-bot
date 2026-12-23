"""What is popular, narrowed by genre."""

from collections.abc import Sequence
from functools import partial

import discord
from medialab_contracts import Genre, MediaType

from medialab_bot.actions.part import Part
from medialab_bot.constants import DISCORD_SELECT_MAX_OPTIONS
from medialab_bot.embeds import title_list_embed
from medialab_bot.titles import from_listing
from medialab_bot.views.base import ActButton, ActView, Reply

TYPE_LABELS = {MediaType.MOVIE: "Movies", MediaType.SHOW: "Shows"}
UNAVAILABLE_MESSAGE = "Could not reach the title catalogue right now. Please try again in a moment."
_NO_TITLES = "No titles found for that choice."


class DiscoverActions(Part):
    async def ask_type(self, reply: Reply) -> None:
        await reply.say(
            "Movies or shows?",
            view=ActView(
                *(
                    ActButton(label, partial(self.popular, media_type=media_type))
                    for media_type, label in TYPE_LABELS.items()
                )
            ),
        )

    async def popular(
        self, reply: Reply, media_type: MediaType | None, genre: str | None = None
    ) -> None:
        """``genre`` is a word of its name at TMDB."""
        if media_type is None and genre is None:
            await self.ask_type(reply)
            return
        media_type = media_type or MediaType.MOVIE
        genres = await self._client.discover_genres(media_type)
        listed = genres.genres if genres is not None else []
        chosen = next((g for g in listed if genre and genre in g.name.casefold()), None)
        if genre is not None and chosen is None:
            await reply.say(
                f"TMDB has no such genre for {TYPE_LABELS[media_type].lower()}."
                if listed
                else UNAVAILABLE_MESSAGE
            )
            return
        await self._list(reply, media_type, chosen, listed)

    async def _list(
        self,
        reply: Reply,
        media_type: MediaType,
        genre: Genre | None,
        genres: Sequence[Genre],
    ) -> None:
        response = await self._client.discover(media_type, genre=genre.id if genre else None)
        if response is None:
            await reply.say(UNAVAILABLE_MESSAGE)
            return
        if not response.items:
            await reply.say(_NO_TITLES)
            return
        titles = [from_listing(item) for item in response.items]
        heading = f"Popular {TYPE_LABELS[media_type].lower()}"
        if genre is not None:
            heading = f"{heading}: {genre.name}"
        narrow = [GenreSelect(partial(self._list, media_type=media_type), genres)] if genres else []
        await self._actions.titles.offer(
            reply,
            titles,
            None,
            "",
            embed=title_list_embed(heading, [title.list_line for title in titles]),
            buttons=narrow,
        )


class GenreSelect(discord.ui.Select):
    """Narrows the popular list to one genre."""

    def __init__(self, show: partial, genres: Sequence[Genre]) -> None:
        self._show = show
        self._all = genres
        self._genres = {str(genre.id): genre for genre in genres[:DISCORD_SELECT_MAX_OPTIONS]}
        super().__init__(
            placeholder="Only one genre...",
            options=[
                discord.SelectOption(label=genre.name, value=value)
                for value, genre in self._genres.items()
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        reply = await Reply.to(interaction)
        await self._show(reply, genre=self._genres[self.values[0]], genres=self._all)
