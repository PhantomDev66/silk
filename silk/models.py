"""Data models used across the Silk library.

All models use Pydantic v2 for validation, serialization, and schema generation.
These are the public types that callers interact with.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class SearchResult(BaseModel):
    """A single search result from DuckDuckGo."""

    title: str
    url: str
    snippet: str
    domain: str = ""
    position: int = 0

    def model_post_init(self, __context: Any) -> None:
        if not self.domain and self.url:
            from urllib.parse import urlparse
            parsed = urlparse(self.url)
            self.domain = parsed.netloc


class Page(BaseModel):
    """Processed web page content, ready for LLM consumption."""

    url: str
    status_code: int = 200
    markdown: str = ""
    html: str = ""
    title: str | None = None
    content_type: str = "other"  # "article", "product", "listing", "other"
    metadata: dict[str, Any] = Field(default_factory=dict)
    links: list[str] = Field(default_factory=list)
    tables: list[dict[str, Any]] = Field(default_factory=list)
    raw_text: str = ""
    embedded_data: dict[str, Any] = Field(default_factory=dict)

    model_config = {"arbitrary_types_allowed": True}


class ResearchReport(BaseModel):
    """Result of a research operation: search + fetch + process."""

    query: str
    sources: list[Page] = Field(default_factory=list)
    markdown: str = ""
    source_count: int = 0
    fetch_errors: list[str] = Field(default_factory=list)

    def model_post_init(self, __context: Any) -> None:
        if self.source_count == 0:
            self.source_count = len(self.sources)


class FetchResult(BaseModel):
    """Raw HTTP response wrapper before content processing."""

    url: str
    status_code: int
    headers: dict[str, str] = Field(default_factory=dict)
    body: bytes = b""
    text: str = ""
    encoding: str = "utf-8"
    elapsed_ms: float = 0.0
    redirect_count: int = 0
    final_url: str = ""

    model_config = {"arbitrary_types_allowed": True}

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 400

    @property
    def is_html(self) -> bool:
        ct = self.headers.get("content-type", "")
        return "text/html" in ct or "application/xhtml" in ct
