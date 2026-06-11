"""Research engine for searching and fetching content."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from silk.client import Client
from silk.models import Page, ResearchReport
from silk.search import search as run_search

logger = logging.getLogger(__name__)


async def research(
    query: str,
    depth: int = 1,
    sources: int = 5,
    output: str = "markdown",
    client: Client | None = None,
) -> ResearchReport:
    """Execute a full research workflow: search -> fetch -> process.
    
    Args:
        query: The search query.
        depth: How many levels of links to follow (currently supports 1).
        sources: How many top search results to fetch.
        output: Output format (markdown or json). Currently mainly affects the markdown field.
        client: Optional Client instance to use for fetching. If None, a new temporary client is used.
        
    Returns:
        A ResearchReport containing the fetched pages and compiled summary.
    """
    own_client = False
    if client is None:
        client = Client(profile="chrome")
        own_client = True

    try:
        # Step 1: Search
        logger.info(f"Researching: {query!r} (sources={sources})")
        search_results = await run_search(query, max_results=sources, client=client)
        
        if not search_results:
            return ResearchReport(
                query=query,
                sources=[],
                markdown=f"# Research Report: {query}\n\nNo search results found.",
                source_count=0,
                fetch_errors=[],
            )
            
        urls_to_fetch = [result.url for result in search_results]
        
        # Step 2: Fetch and process in parallel
        logger.info(f"Fetching {len(urls_to_fetch)} sources...")
        
        async def safe_fetch(url: str) -> Page | Exception:
            try:
                # We expect the client's fetch method to return a Page
                # If the client is missing it (e.g. if we are mocking it), we handle that too.
                # In actual Silk client, client.fetch() returns a Page.
                assert client is not None  # for type checker
                page = await client.fetch(url)
                return page
            except Exception as e:
                logger.warning(f"Error fetching {url}: {e}")
                return e

        # Gather fetch results
        results = await asyncio.gather(*(safe_fetch(url) for url in urls_to_fetch), return_exceptions=True)
        
        pages: list[Page] = []
        errors: list[str] = []
        
        for url, result in zip(urls_to_fetch, results, strict=False):
            if isinstance(result, Page):
                pages.append(result)
            elif isinstance(result, Exception):
                errors.append(f"{url}: {type(result).__name__} - {result!s}")
            else:
                errors.append(f"{url}: Unknown error")
                
        # Step 3: Optional deep fetching (depth > 1)
        # For v0.1, depth > 1 is a stub. We'll implement basic breadth-first next level if needed.
        if depth > 1:
            # Not fully implemented in v0.1, but stubbed for future
            logger.info("Depth > 1 requested, but deep crawling is deferred to future versions.")
            
        # Step 4: Compile report
        markdown_parts = [f"# Research Report: {query}\n"]
        
        markdown_parts.append(f"**Sources fetched:** {len(pages)}")
        markdown_parts.append(f"**Errors:** {len(errors)}\n")
        
        for i, page in enumerate(pages, 1):
            title = page.title or page.url
            markdown_parts.append(f"## {i}. {title}")
            markdown_parts.append(f"**URL:** {page.url}")
            if page.metadata.get("date"):
                markdown_parts.append(f"**Date:** {page.metadata.get('date')}")
            markdown_parts.append("")
            
            # Add snippet of markdown (up to 1500 chars to avoid huge reports, or full if requested)
            md_content = page.markdown.strip()
            if not md_content:
                md_content = page.raw_text.strip()
                
            if md_content:
                markdown_parts.append(md_content)
            else:
                markdown_parts.append("*No text content extracted.*")
                
            markdown_parts.append("\n---\n")

        return ResearchReport(
            query=query,
            sources=pages,
            markdown="\n".join(markdown_parts),
            source_count=len(pages),
            fetch_errors=errors,
        )

    finally:
        if own_client and client is not None:
            await client.__aexit__(None, None, None)
