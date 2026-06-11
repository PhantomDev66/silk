"""DuckDuckGo search integration for Silk.

Provides async web search with automatic fallback:

1. **Primary** – Uses the ``duckduckgo-search`` library (``DDGS.text``).
   Since the library is synchronous, calls are dispatched via
   ``asyncio.to_thread`` to avoid blocking the event loop.

2. **Fallback** – If the primary path fails (missing library, rate-limit,
   or any runtime error), the module falls back to directly scraping
   DuckDuckGo's HTML-only endpoint (``https://html.duckduckgo.com/html/``)
   using ``curl_cffi`` with browser impersonation and ``selectolax`` for
   fast HTML parsing.

All failures are wrapped in :class:`~silk.exceptions.SearchError`.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import unquote, urlparse

from silk._utils import extract_domain
from silk.exceptions import SearchError
from silk.models import SearchResult

logger = logging.getLogger(__name__)

_DDG_HTML_URL = "https://html.duckduckgo.com/html/"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def search(
    query: str,
    max_results: int = 10,
    region: str = "wt-wt",
    time_range: str | None = None,
) -> list[SearchResult]:
    """Search the web via DuckDuckGo.

    Args:
        query: The search query string.
        max_results: Maximum number of results to return (1–30).
        region: DuckDuckGo region code (e.g. ``'us-en'``, ``'wt-wt'``).
        time_range: Optional time filter (``'d'``, ``'w'``, ``'m'``, ``'y'``).

    Returns:
        A list of :class:`SearchResult` objects ordered by relevance.

    Raises:
        SearchError: If both the primary and fallback strategies fail.
    """
    if not query or not query.strip():
        return []

    query = query.strip()
    max_results = max(1, min(max_results, 30))

    try:
        results = await _search_ddgs(query, max_results, region, time_range)
        if results:
            return results
        logger.debug("Primary search returned no results; trying fallback.")
    except Exception as exc:  # noqa: BLE001
        logger.debug("Primary search failed (%s); trying fallback.", exc)

    try:
        return await _search_html_fallback(query, max_results)
    except SearchError:
        raise
    except Exception as exc:
        raise SearchError(
            f"All search strategies failed for query '{query}': {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# Strategy 1 – duckduckgo-search library
# ---------------------------------------------------------------------------

async def _search_ddgs(
    query: str,
    max_results: int,
    region: str,
    time_range: str | None,
) -> list[SearchResult]:
    """Run a search through the ``duckduckgo-search`` library."""
    try:
        from duckduckgo_search import DDGS  # type: ignore[import-untyped]
    except ImportError as exc:
        raise SearchError(
            "The 'duckduckgo-search' package is not installed. "
            "Install it with: pip install duckduckgo-search"
        ) from exc

    def _execute() -> list[dict[str, Any]]:
        with DDGS() as ddgs:
            kwargs: dict[str, Any] = {
                "keywords": query,
                "max_results": max_results,
                "region": region,
            }
            if time_range:
                kwargs["timelimit"] = time_range
            return list(ddgs.text(**kwargs))

    try:
        raw_results: list[dict[str, Any]] = await asyncio.to_thread(_execute)
    except Exception as exc:
        raise SearchError(
            f"DuckDuckGo search failed for '{query}': {exc}"
        ) from exc

    return _map_ddgs_results(raw_results)


def _map_ddgs_results(raw: list[dict[str, Any]]) -> list[SearchResult]:
    """Convert raw duckduckgo-search dicts into ``SearchResult`` objects."""
    results: list[SearchResult] = []
    for idx, item in enumerate(raw):
        url = item.get("href", "")
        results.append(
            SearchResult(
                title=item.get("title", ""),
                url=url,
                snippet=item.get("body", ""),
                domain=extract_domain(url),
                position=idx + 1,
            )
        )
    return results


# ---------------------------------------------------------------------------
# Strategy 2 – Direct HTML scraping fallback
# ---------------------------------------------------------------------------

async def _search_html_fallback(
    query: str,
    max_results: int,
) -> list[SearchResult]:
    """Scrape DuckDuckGo's HTML-only endpoint as a fallback."""
    try:
        from curl_cffi.requests import AsyncSession  # type: ignore[import-untyped]
    except ImportError as exc:
        raise SearchError(
            "The 'curl_cffi' package is required for fallback search. "
            "Install it with: pip install curl_cffi"
        ) from exc

    try:
        from selectolax.lexbor import LexborHTMLParser  # type: ignore[import-untyped]
    except ImportError as exc:
        raise SearchError(
            "The 'selectolax' package is required for fallback search. "
            "Install it with: pip install selectolax"
        ) from exc

    try:
        async with AsyncSession(impersonate="chrome") as session:
            response = await session.post(
                _DDG_HTML_URL,
                data={"q": query},
                timeout=15,
            )
            response.raise_for_status()
            html = response.text
    except Exception as exc:
        raise SearchError(
            f"Fallback HTML search request failed for '{query}': {exc}"
        ) from exc

    return _parse_html_results(html, max_results)


def _parse_html_results(html: str, max_results: int) -> list[SearchResult]:
    """Parse DuckDuckGo HTML search results into ``SearchResult`` objects."""
    from selectolax.lexbor import LexborHTMLParser  # type: ignore[import-untyped]

    parser = LexborHTMLParser(html)
    result_nodes = parser.css(".result")

    results: list[SearchResult] = []
    for idx, node in enumerate(result_nodes):
        if len(results) >= max_results:
            break

        # Title & URL from the title link
        title_link = node.css_first(".result__title a")
        if title_link is None:
            continue

        title = title_link.text(strip=True)
        raw_url = title_link.attributes.get("href", "")
        url = _clean_ddg_url(raw_url)

        if not url:
            continue

        # Snippet text
        snippet_node = node.css_first(".result__snippet")
        snippet = snippet_node.text(strip=True) if snippet_node else ""

        results.append(
            SearchResult(
                title=title,
                url=url,
                snippet=snippet,
                domain=extract_domain(url),
                position=idx + 1,
            )
        )

    return results


def _clean_ddg_url(raw_url: str) -> str:
    """Extract the actual URL from a DuckDuckGo redirect wrapper.

    DDG's HTML results wrap URLs in redirect links like:
    ``//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com&rut=...``
    """
    if not raw_url:
        return ""

    # Handle DDG redirect wrappers
    if "duckduckgo.com/l/" in raw_url or "uddg=" in raw_url:
        parsed = urlparse(raw_url)
        from urllib.parse import parse_qs

        params = parse_qs(parsed.query)
        uddg = params.get("uddg", [None])[0]
        if uddg:
            return unquote(uddg)

    # Ensure absolute URL
    if raw_url.startswith("//"):
        return "https:" + raw_url
    if raw_url.startswith("/"):
        return "https://duckduckgo.com" + raw_url

    return raw_url
