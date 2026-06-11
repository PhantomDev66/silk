"""Context isolation for managing multiple parallel sessions.

Contexts allow AI agents to run multiple isolated web sessions simultaneously
without leaking cookies, headers, or state.
"""

from __future__ import annotations

from typing import Any

from silk.config import SilkConfig
from silk.session import Session


class Context:
    """An isolated environment containing its own session state.
    
    Can be used as an async context manager to ensure proper cleanup.
    """
    
    def __init__(
        self, 
        name: str | None = None,
        profile: str = "chrome", 
        proxy: str | None = None,
        config: SilkConfig | None = None,
    ) -> None:
        """Initialize an isolated context.
        
        Args:
            name: Optional identifier for this context.
            profile: Browser profile to use.
            proxy: Proxy URL.
            config: Custom Silk configuration.
        """
        self.name = name or "default"
        self.session = Session(profile=profile, proxy=proxy, config=config)

    async def __aenter__(self) -> "Context":
        """Enter the async context manager."""
        await self.session.__aenter__()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Exit the async context manager and cleanup the session."""
        await self.session.__aexit__(exc_type, exc_val, exc_tb)

    async def fetch(self, url: str, **kwargs: Any) -> Any:
        """Fetch a URL within this isolated context."""
        return await self.session.fetch(url, **kwargs)

    async def save(self, path: str) -> None:
        """Save context state to disk."""
        await self.session.save(path)

    @classmethod
    async def load(cls, path: str, name: str | None = None) -> "Context":
        """Load an isolated context from disk."""
        ctx = cls(name=name)
        ctx.session = await Session.load(path)
        return ctx
