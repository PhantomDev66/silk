"""Typer CLI application for Silk."""

from __future__ import annotations

import asyncio
import json
from typing import Optional

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

import silk
from silk import fetch as silk_fetch
from silk import research as silk_research
from silk import search as silk_search
from silk.mcp.server import serve as mcp_serve

app = typer.Typer(
    name="silk",
    help="The web, without the browser. TLS-native web client for AI agents.",
    no_args_is_help=True,
)
console = Console()


def _run_async(coro):
    """Helper to run async functions from Typer sync commands."""
    return asyncio.run(coro)


@app.command()
def fetch(
    url: str,
    raw: bool = typer.Option(False, "--raw", help="Output raw HTML instead of Markdown"),
    json_out: bool = typer.Option(False, "--json", help="Output full Page model as JSON"),
):
    """Fetch a URL and print its content."""
    try:
        page = _run_async(silk_fetch(url))
        
        if json_out:
            console.print_json(page.model_dump_json())
            return
            
        if raw:
            print(page.html)
            return
            
        console.print(Markdown(page.markdown))
        
        # Automatización para SPAs (Next.js, Nuxt, etc)
        if page.embedded_data:
            console.print("\n[bold yellow]✨ ¡Estado SPA Detectado Automáticamente![/bold yellow]")
            for key, data in page.embedded_data.items():
                console.print(f"📦 [cyan]{key}[/cyan] extraído sin ejecutar JavaScript.")
            
            console.print("\n[dim]Usa '--json' para ver el volcado completo de la base de datos de la SPA.[/dim]")
            
    except Exception as e:
        console.print(f"[bold red]Error fetching {url}:[/bold red] {e}")
        raise typer.Exit(1)


@app.command()
def search(
    query: str,
    max_results: int = typer.Option(10, "--max", "-m", help="Maximum number of results"),
    json_out: bool = typer.Option(False, "--json", help="Output as JSON"),
):
    """Search the web via DuckDuckGo."""
    try:
        results = _run_async(silk_search(query, max_results=max_results))
        
        if json_out:
            data = [r.model_dump() for r in results]
            console.print_json(json.dumps(data))
            return
            
        for i, r in enumerate(results, 1):
            console.print(f"[bold blue]{i}. {r.title}[/bold blue]")
            console.print(f"[dim]{r.url}[/dim]")
            console.print(f"{r.snippet}\n")
            
    except Exception as e:
        console.print(f"[bold red]Search error:[/bold red] {e}")
        raise typer.Exit(1)


@app.command()
def research(
    query: str,
    sources: int = typer.Option(5, "--sources", "-s", help="Number of sources to fetch"),
    depth: int = typer.Option(1, "--depth", "-d", help="Depth of links to follow"),
    profile: str = typer.Option("chrome", "--profile", "-p", help="Browser profile"),
):
    """Run a full research pipeline: search, fetch, and process."""
    try:
        with console.status(f"[bold green]Researching '{query}'...[/bold green]"):
            report = asyncio.run(silk_research(query, sources=sources, depth=depth, profile=profile))
    
        console.print(f"\n[bold green]Research complete![/bold green] Synthesized from {report.source_count} sources.")
        console.print(Panel(Markdown(report.markdown), title="Research Report"))
                
    except Exception as e:
        console.print(f"[bold red]Research error:[/bold red] {e}")
        raise typer.Exit(1)


@app.command()
def crawl(
    url: str = typer.Argument(..., help="The starting URL to crawl"),
    max_pages: int = typer.Option(5, "--max-pages", "-m", help="Maximum number of pages to fetch"),
    profile: str = typer.Option("chrome", "--profile", "-p", help="Browser profile to use"),
) -> None:
    """Crawl a domain and extract markdown."""
    console.print(f"Crawling {url} up to {max_pages} pages...")
    pages = asyncio.run(silk.crawl(url, max_pages=max_pages, profile=profile))
    
    console.print(f"\n[bold green]Crawl complete![/bold green] Found {len(pages)} pages.")
    for i, page in enumerate(pages):
        console.print(f"\n[bold cyan]Page {i+1}: {page.url}[/bold cyan]")
        preview = page.markdown[:500] + "..." if len(page.markdown) > 500 else page.markdown
        console.print(Panel(Markdown(preview), title=page.title))


@app.command()
def run(
    flow_file: str = typer.Argument(..., help="Path to the flow YAML file"),
) -> None:
    """Execute an automated YAML flow."""
    console.print(f"Running flow from {flow_file}...")
    
    engine = silk.FlowEngine.from_yaml(flow_file)
    result = asyncio.run(engine.run())
    
    if result.success:
        console.print(f"\n[bold green]Flow completed successfully in {result.duration_s:.2f}s![/bold green]")
    else:
        console.print(f"\n[bold red]Flow failed in {result.duration_s:.2f}s:[/bold red] {result.error_message}")
        
    for step in result.step_results:
        color = "green" if step.get("success") else "red"
        action = step.get("action")
        duration = step.get("duration_s", 0)
        console.print(f"  [{color}]Step {step['index'] + 1}[/{color}]: {action} ({duration:.2f}s)")


@app.command()
def serve(
    transport: str = typer.Option("stdio", "--transport", "-t", help="Transport mechanism (stdio, sse, http)"),
    port: int = typer.Option(3000, "--port", "-p", help="Port for SSE/HTTP transports"),
):
    """Start the Silk MCP server."""
    if transport != "stdio":
        console.print(f"[bold green]Starting Silk MCP Server on port {port} ({transport})[/bold green]")
        
    mcp_serve(transport=transport, port=port)


if __name__ == "__main__":
    app()
