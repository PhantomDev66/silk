"""Smart routing for web requests.

In v0.1, the SmartRouter acts as a simple pass-through to Layer 1 (TLS client).
Future versions (v0.3+) will auto-detect JavaScript requirements and escalate
requests to Layer 2 (embedded JS engine) or Layer 3 (browser pool).
"""

from __future__ import annotations

from typing import Any

from silk.client import Client
from silk.models import FetchResult


class SmartRouter:
    """Routes requests to the appropriate processing layer.
    
    Current implementation is Layer 1 only.
    """
    
    def __init__(self) -> None:
        """Initialize the router."""
        pass
        
    async def fetch(self, url: str, client: Client, **kwargs: Any) -> FetchResult:
        """Route a fetch request through the appropriate layer.
        
        Args:
            url: The URL to fetch.
            client: The TLS client to use for Layer 1 requests.
            **kwargs: Additional arguments to pass to the client.
            
        Returns:
            The fetch result.
        """
        # v0.1: Always use Layer 1 (TLS client)
        return await client.get(url, **kwargs)
