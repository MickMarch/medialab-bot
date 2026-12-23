from medialab_contracts import SeasonFollowState, ShowBrowseResponse
from pydantic import BaseModel


class FollowCheckResponse(BaseModel):
    submitted: list[str] = []
    """Episode codes, or the release of a movie."""


class FollowedShow(ShowBrowseResponse):
    """A show with what Auto-download did and still wants."""

    seasons_follow: list[SeasonFollowState] = []
