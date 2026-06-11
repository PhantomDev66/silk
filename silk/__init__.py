"""Silk — The web, without the browser.

TLS-native web client and research engine for AI agents.

Basic usage::

    import silk

    # Fetch a page
    page = await silk.fetch("https://example.com")
    print(page.markdown)

    # Search the web
    results = await silk.search("llama3 fine-tuning")

    # Research a topic
    report = await silk.research("RAG systems 2024", sources=5)

    # Use a persistent session
    async with silk.Session() as session:
        await session.get("https://example.com/login")
        await session.post("/login", data={"user": "...", "pass": "..."})
"""

from __future__ import annotations

__version__ = "0.1.0"

from silk.client import Client
from silk.config import SilkConfig
from silk.content import ContentProcessor
from silk.exceptions import (
    BlockedError,
    ContentError,
    FetchError,
    FetchTimeoutError,
    SearchError,
    SessionError,
    SilkError,
)
from silk.models import FetchResult, Page, ResearchReport, SearchResult
from silk.profiles import BrowserProfile, get_profile, list_profiles
from silk.session import Session
from silk.context import Context
from silk.flow import FlowEngine
from silk.crawler import crawl


async def fetch(url: str, profile: str = "chrome", **kwargs) -> Page:  # type: ignore[no-untyped-def]
    """Fetch a URL and return processed content.

    Convenience function that creates a temporary client.
    For multiple requests, create a Client instance directly.
    """
    async with Client(profile=profile, **kwargs) as client:
        return await client.fetch(url)


async def search(query: str, max_results: int = 10, **kwargs) -> list[SearchResult]:  # type: ignore[no-untyped-def]
    """Search DuckDuckGo and return structured results.

    Convenience function. For advanced usage, use silk.search module directly.
    """
    from silk.search import search as _search

    return await _search(query, max_results=max_results, **kwargs)


async def research(  # type: ignore[no-untyped-def]
    query: str,
    sources: int = 5,
    depth: int = 1,
    **kwargs,
) -> ResearchReport:
    """Search, fetch, and process multiple sources automatically.

    Convenience function. For advanced usage, use silk.research module directly.
    """
    from silk.research import research as _research

    return await _research(query, sources=sources, depth=depth, **kwargs)


__all__ = [
    # Core classes
    "Client",
    "Session",
    "SilkConfig",
    "ContentProcessor",
    # Data models
    "Page",
    "SearchResult",
    "ResearchReport",
    "FetchResult",
    "BrowserProfile",
    # Convenience functions
    "fetch",
    "search",
    "research",
    # Utilities
    "get_profile",
    "list_profiles",
    # Exceptions
    "SilkError",
    "FetchError",
    "BlockedError",
    "FetchTimeoutError",
    "SearchError",
    "SessionError",
    "ContentError",
    # Metadata
    "__version__",
]
