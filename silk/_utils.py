"""Internal utilities for Silk. Not part of the public API."""

from __future__ import annotations

import asyncio
import random
import time
from typing import Any, Callable, TypeVar
from urllib.parse import urljoin, urlparse

T = TypeVar("T")


async def retry_async(
    func: Callable[..., Any],
    *args: Any,
    max_retries: int = 3,
    retry_on_status: tuple[int, ...] = (429, 500, 502, 503, 504),
    backoff_base: float = 1.0,
    backoff_max: float = 30.0,
    jitter: float = 0.5,
    **kwargs: Any,
) -> Any:
    """Retry an async function with exponential backoff and jitter.

    Args:
        func: Async callable to retry.
        max_retries: Maximum number of retry attempts (0 = no retries).
        retry_on_status: HTTP status codes that trigger a retry.
        backoff_base: Base delay in seconds for exponential backoff.
        backoff_max: Maximum delay between retries.
        jitter: Random jitter factor (0.0 to 1.0).
    """
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            result = await func(*args, **kwargs)

            # If the result has a status_code attribute, check it
            status = getattr(result, "status_code", None)
            if status is not None and status in retry_on_status and attempt < max_retries:
                delay = _backoff_delay(attempt, backoff_base, backoff_max, jitter)
                await asyncio.sleep(delay)
                continue

            return result
        except Exception as exc:
            last_error = exc
            if attempt < max_retries:
                delay = _backoff_delay(attempt, backoff_base, backoff_max, jitter)
                await asyncio.sleep(delay)
            else:
                raise

    # Should not reach here, but satisfy type checker
    if last_error:
        raise last_error


def _backoff_delay(attempt: int, base: float, maximum: float, jitter: float) -> float:
    """Calculate delay with exponential backoff and jitter."""
    delay = min(base * (2 ** attempt), maximum)
    if jitter > 0:
        delay += random.uniform(0, jitter * delay)
    return delay


async def human_delay(min_delay: float, max_delay: float) -> None:
    """Sleep for a random duration to mimic human timing."""
    if max_delay > 0:
        delay = random.uniform(min_delay, max_delay)
        await asyncio.sleep(delay)


def normalize_url(url: str, base_url: str | None = None) -> str:
    """Normalize a URL, optionally resolving relative paths against a base."""
    if base_url:
        url = urljoin(base_url, url)

    parsed = urlparse(url)
    if not parsed.scheme:
        url = "https://" + url
        parsed = urlparse(url)

    return parsed.geturl()


def extract_domain(url: str) -> str:
    """Extract the domain (netloc) from a URL."""
    parsed = urlparse(url)
    return parsed.netloc


def is_html_content_type(content_type: str) -> bool:
    """Check if a Content-Type header indicates HTML."""
    ct = content_type.lower()
    return "text/html" in ct or "application/xhtml" in ct


class Timer:
    """Simple context manager for timing operations."""

    def __init__(self) -> None:
        self.start_time: float = 0.0
        self.elapsed_ms: float = 0.0

    def __enter__(self) -> "Timer":
        self.start_time = time.monotonic()
        return self

    def __exit__(self, *args: Any) -> None:
        self.elapsed_ms = (time.monotonic() - self.start_time) * 1000
