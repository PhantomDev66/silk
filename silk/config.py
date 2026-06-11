"""Global configuration and defaults for Silk."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SilkConfig:
    """Configuration for a Silk client instance.

    All values have sensible defaults. Override as needed::

        config = SilkConfig(timeout=60.0, max_retries=5)
        client = Client(config=config)
    """

    # Network
    timeout: float = 30.0
    max_retries: int = 3
    verify_ssl: bool = True
    proxy: str | None = None

    # Retry behavior
    retry_on_status: tuple[int, ...] = (429, 500, 502, 503, 504)
    retry_backoff_base: float = 1.0
    retry_backoff_max: float = 30.0
    retry_jitter: float = 0.5

    # Request timing (seconds)
    min_delay: float = 0.0
    max_delay: float = 0.0

    # Content processing
    max_content_length: int = 10 * 1024 * 1024  # 10 MB
    extract_links: bool = True
    extract_tables: bool = True
    extract_embedded_data: bool = True

    # Browser profile
    default_profile: str = "chrome"

    # Search
    search_max_results: int = 10
    search_region: str = "wt-wt"

    # Research
    research_depth: int = 1
    research_sources: int = 5


# Singleton default config
DEFAULT_CONFIG = SilkConfig()
