"""Benchmark runner for Silk."""

import asyncio
import json
import time
from pathlib import Path

from rich.console import Console
from rich.progress import track

import silk
from silk.exceptions import BlockedError

console = Console()


async def run_benchmark():
    urls_file = Path(__file__).parent / "urls.txt"
    if not urls_file.exists():
        console.print("[bold red]urls.txt not found![/bold red]")
        return
        
    urls = [line.strip() for line in urls_file.read_text().splitlines() if line.strip() and not line.startswith("#")]
    
    console.print(f"Starting benchmark on {len(urls)} URLs...")
    
    results = []
    success_count = 0
    block_count = 0
    error_count = 0
    
    async with silk.Client() as client:
        # Note: In a real benchmark, we'd probably want to run these sequentially 
        # or with controlled concurrency to avoid getting IP-banned.
        # Here we run sequentially for reliability.
        for url in track(urls, description="Fetching..."):
            start = time.monotonic()
            try:
                page = await client.fetch(url)
                duration = time.monotonic() - start
                
                results.append({
                    "url": url,
                    "status": page.status_code,
                    "success": True,
                    "blocked": False,
                    "duration_s": duration,
                    "content_length": len(page.markdown),
                })
                success_count += 1
                
            except BlockedError as e:
                duration = time.monotonic() - start
                results.append({
                    "url": url,
                    "status": getattr(e, "status_code", 0),
                    "success": False,
                    "blocked": True,
                    "duration_s": duration,
                    "error": str(e),
                })
                block_count += 1
                
            except Exception as e:
                duration = time.monotonic() - start
                results.append({
                    "url": url,
                    "status": getattr(e, "status_code", 0),
                    "success": False,
                    "blocked": False,
                    "duration_s": duration,
                    "error": str(e),
                })
                error_count += 1
                
            # Be polite to the servers and our own IP
            await asyncio.sleep(1)
            
    # Print summary
    console.print("\n[bold]Benchmark Summary[/bold]")
    console.print(f"Total URLs: {len(urls)}")
    console.print(f"Success:    [green]{success_count}[/green] ({(success_count/len(urls))*100:.1f}%)")
    console.print(f"Blocked:    [yellow]{block_count}[/yellow] ({(block_count/len(urls))*100:.1f}%)")
    console.print(f"Errors:     [red]{error_count}[/red] ({(error_count/len(urls))*100:.1f}%)")
    
    # Save results
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / "report.json"
    
    with open(out_file, "w") as f:
        json.dump({
            "summary": {
                "total": len(urls),
                "success": success_count,
                "blocked": block_count,
                "errors": error_count,
            },
            "results": results
        }, f, indent=2)
        
    console.print(f"\nDetailed report saved to {out_file}")


if __name__ == "__main__":
    asyncio.run(run_benchmark())
