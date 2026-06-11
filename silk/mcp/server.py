"""MCP Server for Silk.

Exposes Silk's capabilities as Model Context Protocol tools.
Supports stdio, sse, and http transports.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

import silk

# Never print to stdout when running MCP over stdio
logger = logging.getLogger("silk.mcp")

mcp = FastMCP("silk-web")


@mcp.tool()
async def web_search(query: str, max_results: int = 10) -> list[dict[str, str | int]]:
    """Search DuckDuckGo for a query and return structured results.
    
    Args:
        query: The search query string.
        max_results: Maximum number of results to return (default: 10).
        
    Returns:
        List of dictionaries containing title, url, snippet, domain, and position.
    """
    logger.info(f"MCP tool web_search called: query={query!r}")
    results = await search(query, max_results=max_results)
    return [r.model_dump() for r in results]


@mcp.tool()
async def web_fetch(url: str, extract_links: bool = False) -> dict[str, str | dict | list]:
    """Fetch a URL and return clean markdown content.
    
    Args:
        url: The URL to fetch.
        extract_links: Whether to include extracted links in the response (default: False).
        
    Returns:
        Dictionary containing title, markdown content, and optionally links.
    """
    logger.info(f"MCP tool web_fetch called: url={url!r}")
    page = await fetch(url)
    
    result = {
        "title": page.title or "",
        "markdown": page.markdown,
        "content_type": page.content_type,
    }
    
    if extract_links:
        result["links"] = page.links
        
    return result


@mcp.tool()
async def web_research(query: str, sources: int = 5, depth: int = 1) -> dict[str, str | int | list]:
    """Search, fetch, and process multiple sources automatically to compile a research report.
    
    Args:
        query: The search query.
        sources: Number of top search results to fetch and read (default: 5).
        depth: How many levels of links to follow (currently supports 1).
        profile: The browser profile to use (e.g., 'chrome', 'firefox', 'safari').
        
    Returns:
        Dictionary containing the combined markdown report and source metadata.
    """
    logger.info(f"MCP tool web_research called: query={query!r}, sources={sources}")
    report = await silk.research(query, sources=sources, depth=depth, profile=profile)
    
    return report.model_dump()


@mcp.tool()
async def web_crawl(url: str, max_pages: int = 5, profile: str = "chrome") -> dict[str, Any]:
    """Crawl a website starting from the given URL and extract markdown from its pages.
    
    Args:
        url: The starting URL to crawl.
        max_pages: Maximum number of pages to crawl (limit to 10 max to save time).
        profile: The browser profile to use (e.g., 'chrome', 'firefox', 'safari').
        
    Returns:
        A list of fetched pages with markdown content.
    """
    pages = await silk.crawl(url, max_pages=min(max_pages, 10), profile=profile)
    return {
        "start_url": url,
        "pages_crawled": len(pages),
        "results": [
            {"url": p.url, "title": p.title, "markdown": p.markdown}
            for p in pages
        ]
    }


@mcp.tool()
async def web_session(flow_yaml: str) -> dict[str, Any]:
    """Execute a multi-step automated flow defined in YAML format.
    
    This is useful for workflows that require fetching multiple pages in sequence
    while maintaining context/cookies (e.g., login flows, multi-page data extraction).
    
    Args:
        flow_yaml: The YAML string defining the flow steps.
                   Example:
                   name: test
                   steps:
                     - fetch: "https://example.com"
                     - assert:
                         - contains: "Example Domain"
                         
    Returns:
        The result of the flow execution.
    """
    engine = silk.FlowEngine.from_yaml(flow_yaml)
    result = await engine.run()
    return result.model_dump()


def serve(transport: str = "stdio", port: int = 3000) -> None:
    """Run the MCP server.
    
    Args:
        transport: 'stdio', 'sse', or 'http'.
        port: Port to listen on (only used for 'sse' or 'http').
    """
    if transport == "stdio":
        # Disable all logging to stdout to prevent JSON-RPC corruption
        logging.basicConfig(level=logging.ERROR, stream=sys.stderr)
        mcp.run(transport="stdio")
    elif transport == "sse":
        logging.basicConfig(level=logging.INFO)
        mcp.run(transport="sse", port=port)
    elif transport == "http" or transport == "streamable-http":
        logging.basicConfig(level=logging.INFO)
        # FastMCP might map 'http' to a specific backend in some versions, but 
        # usually 'sse' is what people mean by HTTP transport in MCP.
        # But we pass the string through to FastMCP.
        mcp.run(transport="sse", port=port)  # FastMCP usually uses SSE for HTTP
    else:
        print(f"Unknown transport: {transport}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    serve()
