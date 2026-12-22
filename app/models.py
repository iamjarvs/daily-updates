from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


CategoryType = Literal["brand_mention", "ai_field_intel"]

SourceType = Literal[
    "news",
    "press_release",
    "reddit",
    "linkedin",
    "hackernews",
    "nvidia_forum",
    "github",
    "lobsters",
    "k8s_discuss",
    "nanog",
    "neteng_se",
    "forum",
]


class SyndicatedOutlet(BaseModel):
    site: str = Field(..., min_length=1, max_length=120)
    url: str = Field(..., min_length=4, max_length=2048)


class MentionIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=400)
    url: str = Field(..., min_length=8, max_length=2048)
    source_type: SourceType
    category: CategoryType = "brand_mention"
    outlet: str = Field(..., min_length=1, max_length=160)
    author: Optional[str] = Field(default=None, max_length=160)
    summary: str = Field(default="", max_length=2000)
    published_at: Optional[str] = Field(default=None, max_length=64)
    story_key: Optional[str] = Field(default=None, max_length=160)
    also_listed_on: list[SyndicatedOutlet] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    @field_validator("title", "outlet", "summary", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class IngestBatchRequest(BaseModel):
    mentions: list[MentionIn] = Field(default_factory=list)
    sources_checked: list[str] = Field(default_factory=lambda: ["news", "reddit", "linkedin"])
    status: Literal["success", "partial", "error"] = "success"
    notes: str = Field(default="", max_length=2000)
    started_at: Optional[str] = None


class MentionOut(BaseModel):
    id: int
    canonical_url: str
    title: str
    source_type: SourceType
    category: CategoryType
    outlet: str
    author: Optional[str]
    summary: str
    published_at: str
    discovered_at: str
    story_key: Optional[str]
    also_listed_on: list[SyndicatedOutlet]
    tags: list[str]
    is_syndicated: bool
    is_favourite: bool = False


class FavouriteToggleRequest(BaseModel):
    is_favourite: Optional[bool] = None


class SyncRunOut(BaseModel):
    id: int
    started_at: str
    completed_at: str
    status: str
    sources_checked: list[str]
    new_mentions: int
    syndications_merged: int
    duplicates_skipped: int
    rejected_self_posts: int
    notes: str


class IngestBatchResponse(BaseModel):
    run_id: int
    new_mentions: int
    syndications_merged: int
    duplicates_skipped: int
    rejected_self_posts: int
    total_received: int
