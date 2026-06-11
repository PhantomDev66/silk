"""Automated domain crawling logic."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import urlparse

from silk.context import Context
from silk.models import Page

logger = logging.getLogger(__name__)


async def crawl(
    start_url: str,
    max_depth: int = 2,
    max_pages: int = 10,
    profile: str = "chrome",
    proxy: str | None = None,
) -> list[Page]:
    """Crawl a domain starting from a URL.
    
    Args:
        start_url: The URL to begin crawling from.
        max_depth: Maximum depth to follow links (0 = just the start page).
        max_pages: Maximum number of total pages to fetch.
        profile: The browser profile to use.
        proxy: Optional proxy URL.
        
    Returns:
        A list of fetched and processed Page objects.
    """
    domain = urlparse(start_url).netloc
    
    visited: set[str] = set()
    queue: list[tuple[str, int]] = [(start_url, 0)]
    results: list[Page] = []
    
    logger.info(f"Starting crawl of {domain} from {start_url} (depth={max_depth}, limit={max_pages})")
    
    async with Context(profile=profile, proxy=proxy) as ctx:
        while queue and len(results) < max_pages:
            current_url, current_depth = queue.pop(0)
            
            if current_url in visited:
                continue
                
            visited.add(current_url)
            
            try:
                page = await ctx.fetch(current_url)
                results.append(page)
                
                logger.info(f"Crawled: {current_url}")
                
                # Add new links to queue if within depth
                if current_depth < max_depth:
                    for link in page.links:
                        # Only follow same-domain links
                        if urlparse(link).netloc == domain and link not in visited:
                            queue.append((link, current_depth + 1))
                            
            except Exception as e:
                logger.warning(f"Failed to fetch {current_url}: {e}")
                
            # Rate limiting / human timing is handled internally by Client, 
            # but we can add an extra sleep here if needed for crawls.
            await asyncio.sleep(1)
            
    return results
