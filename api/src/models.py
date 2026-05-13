from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class _StudioRef(BaseModel):
    name: str = Field(alias="Name")

    model_config = {"populate_by_name": True}


class JellyfinItem(BaseModel):
    """Subset of fields we care about from Jellyfin's item payloads."""

    id: str = Field(alias="Id")
    name: str = Field(alias="Name")
    type: str = Field(alias="Type", default="")
    year: int | None = Field(alias="ProductionYear", default=None)
    genres: list[str] = Field(alias="Genres", default_factory=list)
    overview: str = Field(alias="Overview", default="")
    community_rating: float | None = Field(alias="CommunityRating", default=None)
    runtime_ticks: int | None = Field(alias="RunTimeTicks", default=None)
    date_created: str | None = Field(alias="DateCreated", default=None)
    studios: list[_StudioRef] = Field(alias="Studios", default_factory=list)

    model_config = {"populate_by_name": True}

    @property
    def runtime_minutes(self) -> int | None:
        if self.runtime_ticks is None:
            return None
        return self.runtime_ticks // 600_000_000

    @property
    def studio_names(self) -> list[str]:
        return [s.name for s in self.studios if s.name]


class LLMPick(BaseModel):
    """What the LLM emits per pick."""

    jellyfin_item_id: str
    title: str
    confidence: float = Field(ge=0.0, le=1.0)
    category: Literal["safe_bet", "stretch_pick"]
    reason: str


class LLMResponse(BaseModel):
    picks: list[LLMPick]


class PickOut(BaseModel):
    """What the API returns to the web client per pick.

    Poster + deep-link URLs are composed client-side from window.location so
    they adapt to whatever host the dashboard is being accessed from.
    """

    item_id: str
    title: str
    year: int | None
    type: str
    overview: str
    genres: list[str]
    runtime_minutes: int | None
    confidence: float
    category: str
    reason: str


class PicksResponse(BaseModel):
    batch_id: int
    generated_at: datetime
    model: str
    picks: list[PickOut]


class RegenerateResponse(BaseModel):
    batch_id: int
    generated_at: datetime
    pick_count: int
    collection_written: bool


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    jellyfin_reachable: bool
    llm_reachable: bool
    last_batch_at: datetime | None


class StudioSyncEntry(BaseModel):
    studio: str
    collection_name: str
    item_count: int


class StudioSyncResponse(BaseModel):
    synced_at: datetime
    total_items_scanned: int
    studios_synced: int
    skipped_below_threshold: int
    studios: list[StudioSyncEntry]
