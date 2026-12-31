import pytest
from medialab_contracts import DiscoverItem, JobProgress, MediaType, TransferInfo, UndatedTitle

from medialab_bot.embeds import display_title, jobs_embed, storage_embed, transfers_embed
from medialab_bot.format import PROGRESS_BAR_EMPTY, PROGRESS_BAR_FILLED
from medialab_bot.releases import upcoming_lines
from medialab_bot.schemas.jobs import JobsResponse, JobView
from medialab_bot.schemas.system import DiskUsageResponse
from medialab_bot.schemas.tmdb import TmdbSearchResult
from medialab_bot.schemas.transfers import MergedTransfersResponse
from medialab_bot.titles import from_followed, from_listing, from_search


def _make_transfer(**kwargs) -> TransferInfo:
    defaults = {
        "name": "Dune.2021.mkv",
        "size": 8_000_000_000,
        "progress": 0.45,
        "hash": "abc123",
        "state": "downloading",
        "download_speed": 5_000_000,
        "upload_speed": 0,
        "eta_seconds": 900,
        "save_path": "/media/downloads",
    }
    return TransferInfo(**{**defaults, **kwargs})


def _transfers_response(transfers: list[TransferInfo]) -> MergedTransfersResponse:
    return MergedTransfersResponse(
        status="success",
        transfers={"status": "success", "message": "", "data": transfers},
        jobs=[],
    )


def _make_job(**kwargs) -> JobView:
    defaults = {
        "id": "job-abc",
        "torrent_hash": "abc123",
        "release_name": "Dune.2021.1080p",
        "media_type": MediaType.MOVIE,
        "tmdb_id": 438631,
        "status": "DOWNLOADING",
        "created_at": "2026-06-26T00:00:00+00:00",
        "updated_at": "2026-06-26T00:00:00+00:00",
    }
    return JobView(**{**defaults, **kwargs})


# --- transfers_embed ---


def test_transfers_embed_one_field_per_transfer():
    response = _transfers_response([_make_transfer(name=f"Movie{i}.mkv") for i in range(3)])
    embed = transfers_embed(response)
    assert len(embed.fields) == 3


def test_transfers_embed_field_contains_name_and_progress():
    response = _transfers_response([_make_transfer(name="Dune.mkv", progress=0.75)])
    field = transfers_embed(response).fields[0]
    assert "Dune.mkv" in field.name
    assert "75" in (field.value or "") or "75" in field.name


def test_transfers_embed_field_contains_state():
    response = _transfers_response([_make_transfer(state="seeding")])
    field = transfers_embed(response).fields[0]
    assert "seeding" in (field.value or "").lower() or "seeding" in field.name.lower()


# --- jobs_embed ---


def test_jobs_embed_one_field_per_job():
    response = JobsResponse(
        status="success", jobs=[_make_job(), _make_job(id="job-def", torrent_hash="def")]
    )
    assert len(jobs_embed(response.jobs).fields) == 2


def test_jobs_embed_shows_status_and_error():
    response = JobsResponse(
        status="success",
        jobs=[_make_job(status="FAILED", last_error="RENAME: no season")],
    )
    field = jobs_embed(response.jobs).fields[0]
    assert "FAILED" in (field.value or "")
    assert "no season" in (field.value or "")


def _progress(progress: float = 0.42, eta_seconds: int | None = 12 * 60) -> JobProgress:
    return JobProgress(
        progress=progress, download_speed=3_100_000, eta_seconds=eta_seconds, state="downloading"
    )


def test_jobs_embed_active_job_shows_bar_percent_and_eta():
    response = JobsResponse(status="success", jobs=[_make_job(progress=_progress())])
    value = jobs_embed(response.jobs).fields[0].value or ""
    assert PROGRESS_BAR_FILLED in value
    assert PROGRESS_BAR_EMPTY in value
    assert "42% - ETA 12m" in value


def test_jobs_embed_unknown_eta_shows_dash():
    response = JobsResponse(
        status="success", jobs=[_make_job(progress=_progress(eta_seconds=None))]
    )
    assert "42% - ETA -" in (jobs_embed(response.jobs).fields[0].value or "")


def test_jobs_embed_job_without_progress_has_no_bar():
    response = JobsResponse(
        status="success",
        jobs=[_make_job(progress=_progress()), _make_job(id="job-def", status="DONE")],
    )
    value = jobs_embed(response.jobs).fields[1].value or ""
    assert PROGRESS_BAR_FILLED not in value
    assert PROGRESS_BAR_EMPTY not in value
    assert "ETA" not in value


# --- storage_embed ---


def test_storage_embed_contains_free_gb():
    response = DiskUsageResponse(
        status="success",
        path="/media",
        total_gb=2000.0,
        used_gb=800.0,
        free_gb=1200.0,
        used_percent=40.0,
    )
    embed = storage_embed(response)
    combined = " ".join(f.value or "" for f in embed.fields) + (embed.description or "")
    assert "1200" in combined or "1200.0" in combined


def test_storage_embed_contains_used_percent():
    response = DiskUsageResponse(
        status="success",
        path="/media",
        total_gb=2000.0,
        used_gb=800.0,
        free_gb=1200.0,
        used_percent=40.0,
    )
    embed = storage_embed(response)
    combined = " ".join(f.value or "" for f in embed.fields) + (embed.description or "")
    assert "40" in combined


def test_transfers_embed_caps_fields_at_discord_limit_and_says_how_many_more():
    from medialab_bot.constants import DISCORD_EMBED_MAX_FIELDS

    transfers = [_make_transfer(name=f"t{i}", hash=f"h{i}") for i in range(30)]
    embed = transfers_embed(_transfers_response(transfers))
    assert len(embed.fields) == DISCORD_EMBED_MAX_FIELDS
    assert "5 more" in (embed.footer.text or "")


def test_transfers_embed_has_no_footer_when_within_limit():
    embed = transfers_embed(_transfers_response([_make_transfer()]))
    assert embed.footer.text is None


def test_jobs_embed_caps_fields_at_discord_limit():
    from medialab_bot.constants import DISCORD_EMBED_MAX_FIELDS

    jobs = [_make_job(id=f"j{i}", torrent_hash=f"h{i}") for i in range(27)]
    embed = jobs_embed(jobs)
    assert len(embed.fields) == DISCORD_EMBED_MAX_FIELDS
    assert "2 more" in (embed.footer.text or "")


@pytest.mark.parametrize(
    ("year", "country", "text"),
    [
        ("2001", "UK", "The Office (UK, 2001)"),
        (None, "UK", "The Office (UK)"),
        ("2001", None, "The Office (2001)"),
        (None, None, "The Office"),
    ],
)
def test_a_title_says_where_it_is_from(year, country, text):
    assert display_title("The Office", year, country) == text


def test_every_source_of_a_title_keeps_its_country():
    office = {"tmdb_id": 2996, "title": "The Office", "year": "2001", "country": "UK"}
    found = TmdbSearchResult(
        **office, media_type="tv", overview="", vote_average=8.0, poster_path=None
    )
    listed = DiscoverItem(**office, media_type=MediaType.SHOW)
    followed = UndatedTitle(**office, media_type=MediaType.SHOW)
    titles = (from_search(found), from_listing(listed), from_followed(followed))
    assert {title.name for title in titles} == {"The Office (UK, 2001)"}
    [_, line] = upcoming_lines([], [], [followed], [])[:2]
    assert "The Office (UK, 2001)" in line and "(show)" in line
