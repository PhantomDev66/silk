"""Example script demonstrating the research capabilities of Silk."""

import asyncio
from rich.console import Console
from rich.markdown import Markdown

import silk


async def run_research():
    console = Console()
    
    query = "Best practices for writing Python async code 2024"
    
    console.print(f"[bold cyan]Searching for:[/bold cyan] {query}")
    
    # Run the research pipeline
    # This will search DDG, fetch the top 3 results in parallel,
    # extract the content, and compile a single Markdown report.
    report = await silk.research(query, sources=3)
    
    console.print(f"[bold green]Research complete![/bold green] Found {report.source_count} sources.")
    if report.fetch_errors:
        console.print(f"[bold yellow]Errors:[/bold yellow] {len(report.fetch_errors)}")
        
    console.print("\n[bold]Report Summary:[/bold]")
    console.print(Markdown(report.markdown))


if __name__ == "__main__":
    asyncio.run(run_research())
