"""Who plays in a title, and what else they were in."""

from functools import partial

from discord.utils import escape_markdown
from medialab_contracts import CreditKind, ImageSize, MediaType, image_url

from medialab_bot.actions.part import NO_ANSWER_MESSAGE, Part
from medialab_bot.constants import DISCORD_SELECT_MAX_OPTIONS
from medialab_bot.embeds import title_list_embed
from medialab_bot.matching import plain
from medialab_bot.titles import Title, from_listing
from medialab_bot.views.base import Option, Reply

NOBODY_TEXT = "I know nobody called **{name}**."
_NO_CAST_TEXT = "TMDB lists no cast for **{name}**."
_NO_CREDITS_TEXT = "TMDB lists nothing of that kind with **{name}**."
_CHOOSE_PERSON = "What else were they in?"
_KINDS = {None: CreditKind.ALL, MediaType.MOVIE: CreditKind.MOVIE, MediaType.SHOW: CreditKind.SHOW}
_WORKS = {
    CreditKind.ALL: "Movies and shows",
    CreditKind.MOVIE: "Movies",
    CreditKind.SHOW: "Shows",
}


class PeopleActions(Part):
    async def find(self, reply: Reply, name: str, media_type: MediaType | None = None) -> None:
        await reply.busy(f"Looking for **{escape_markdown(name)}**...")
        response = await self._client.search_people(name)
        if response is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        people = response.results
        if not people:
            await reply.say(NOBODY_TEXT.format(name=escape_markdown(name)))
            return
        kind = _KINDS[media_type]
        # The best known one comes first; others of the same name rarely matter.
        if len(people) == 1 or plain(people[0].name) == plain(name):
            await self.person(reply, person_id=people[0].person_id, kind=kind)
            return
        await reply.offer(
            "Who do you mean?",
            [
                Option(
                    label=person.name,
                    details=", ".join([person.known_for_department, *person.known_for]).strip(", "),
                    act=partial(self.person, person_id=person.person_id, kind=kind),
                )
                for person in people
            ],
        )

    async def person(self, reply: Reply, *, person_id: int, kind: CreditKind) -> None:
        page = await self._client.person_credits(person_id, kind)
        if page is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        titles = [from_listing(credit) for credit in page.credits]
        if not titles:
            await reply.say(_NO_CREDITS_TEXT.format(name=escape_markdown(page.name)))
            return
        embed = title_list_embed(
            f"{_WORKS[kind]} with {page.name}", [title.list_line for title in titles]
        )
        photo = image_url(page.profile_path, ImageSize.PROFILE)
        if photo is not None:
            embed.set_thumbnail(url=photo)
        await self._actions.titles.offer(reply, titles, None, "", embed=embed)

    async def cast(self, reply: Reply, title: Title) -> None:
        detail = None
        if title.tmdb_id is not None:
            detail = await self._client.title_detail(title.media_type, title.tmdb_id)
        if detail is None:
            await reply.say(NO_ANSWER_MESSAGE)
            return
        crew = [(member.person_id, member.name, member.job) for member in detail.key_crew]
        cast = [(member.person_id, member.name, member.character) for member in detail.cast]
        # One entry each: someone may direct and play.
        parts: dict[int, tuple[str, list[str]]] = {}
        for person_id, name, part in [*crew, *cast]:
            parts.setdefault(person_id, (name, []))[1].append(part)
        people = list(parts.items())[:DISCORD_SELECT_MAX_OPTIONS]
        if not people:
            await reply.say(_NO_CAST_TEXT.format(name=title.name))
            return
        lines = [
            f"**{escape_markdown(name)}** - {escape_markdown(', '.join(filter(None, roles)))}"
            for _, (name, roles) in people
        ]
        embed = title_list_embed(f"Cast of {title.name}", lines)
        await reply.offer(
            "",
            [
                Option(
                    label=name,
                    details=", ".join(filter(None, roles)),
                    act=partial(self.person, person_id=person_id, kind=CreditKind.ALL),
                )
                for person_id, (name, roles) in people
            ],
            embed=embed,
            placeholder=_CHOOSE_PERSON,
        )
