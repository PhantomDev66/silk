"""
SPA (Single Page Application) Embedded Data Extraction Example.

Many modern websites built with Next.js, Nuxt.js, or generic SSR (Server Side Rendering)
embed their entire initial state as a JSON blob inside the HTML. 

Silk automatically detects these payloads (`__NEXT_DATA__`, `__NUXT__`, `__INITIAL_STATE__`)
and parses them for you, allowing you to bypass JavaScript execution entirely while still
extracting all the structured data!
"""

import asyncio
import json

from silk import fetch


async def main():
    # We will fetch a target that is known to be a Next.js application.
    # Often, ecommerce sites or modern blogs use this architecture.
    url = "https://vercel.com/blog"
    print(f"Fetching {url}...\n")
    
    page = await fetch(url)
    
    # Check if Silk automatically found embedded data
    if not page.embedded_data:
        print("No SPA embedded data found on this page.")
        return

    print("✨ SPA State Automatically Detected!")
    for key, data in page.embedded_data.items():
        print(f"\n📦 Payload: {key}")
        
        # Let's preview the structure. Usually, it's a deep JSON dictionary.
        # We will format it nicely to show the top-level keys.
        if isinstance(data, dict):
            print("Top-level keys found:")
            for k in data.keys():
                print(f"  - {k}")
                
            # If it's a Next.js app, 'props' usually contains the page data.
            if "props" in data:
                print("\nNested 'props' keys:")
                for k in data["props"].keys():
                    print(f"  - {k}")
                    
        # Preview a small snippet of the raw JSON
        json_str = json.dumps(data, indent=2)
        preview = json_str[:500] + "\n... [truncated]" if len(json_str) > 500 else json_str
        print(f"\nJSON Preview:\n{preview}")


if __name__ == "__main__":
    asyncio.run(main())
