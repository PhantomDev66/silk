"""Async HTTP client with browser-grade TLS impersonation.

This module provides :class:`Client`, the core networking primitive of Silk.
It wraps :mod:`curl_cffi` to present a genuine browser TLS fingerprint while
exposing a clean async/await interface.

Features:
    - Browser-accurate TLS/JA3/HTTP2 fingerprints via curl_cffi
    - Automatic retry with exponential back-off on transient errors
    - Human-like inter-request delays to avoid rate-limiting
    - Referer-chain tracking across sequential requests
    - Anti-bot block detection (Cloudflare, DataDome, PerimeterX)
    - Proxy support (HTTP, HTTPS, SOCKS5)
    - Async context-manager lifecycle

Basic usage::

    async with Client(profile="chrome") as client:
        result = await client.get("https://example.com")
        print(result.status_code, result.text[:200])

        page = await client.fetch("https://example.com/article")
        print(page.markdown)
"""

from __future__ import annotations

import logging
import re
from typing import Any

from curl_cffi import CurlError
from curl_cffi.requests import AsyncSession, Response

from silk._utils import Timer, human_delay, normalize_url, retry_async
from silk.config import DEFAULT_CONFIG, SilkConfig
from silk.exceptions import (
    BlockedError,
    FetchError,
    FetchTimeoutError,
    TooManyRedirectsError,
)
from silk.models import FetchResult, Page
from silk.profiles import BrowserProfile, get_profile

logger = logging.getLogger("silk.client")

# ---------------------------------------------------------------------------
# Anti-bot detection patterns
# ---------------------------------------------------------------------------

_CLOUDFLARE_MARKERS: tuple[str, ...] = (
    "Attention Required! | Cloudflare",
    "cf-browser-verification",
    "cf_chl_opt",
    "challenges.cloudflare.com",
    "Just a moment...",
    "_cf_chl_tk",
    "ray ID",
)

_DATADOME_MARKERS: tuple[str, ...] = (
    "DataDome",
    "datadome.co",
    "dd.datadome",
)

_PERIMETERX_MARKERS: tuple[str, ...] = (
    "blocked by PerimeterX",
    "perimeterx",
    "px-captcha",
)

_GENERIC_BLOCK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"access\s+denied", re.IGNORECASE),
    re.compile(r"automated\s+access", re.IGNORECASE),
    re.compile(r"bot\s+detection", re.IGNORECASE),
    re.compile(r"please\s+verify\s+you\s+are\s+a?\s*human", re.IGNORECASE),
)

# Maximum number of redirects before we bail out.
_MAX_REDIRECTS = 20


class Client:
    """Async HTTP client with browser-grade TLS impersonation.

    The client maintains an internal :class:`curl_cffi.requests.AsyncSession`
    configured to present the exact TLS fingerprint of a real browser.

    Args:
        profile: Browser profile name (see :func:`silk.profiles.get_profile`).
        proxy: Optional proxy URL (``http://``, ``https://``, ``socks5://``).
        timeout: Per-request timeout in seconds.
        max_retries: How many times to retry on transient HTTP errors.
        verify_ssl: Whether to verify TLS certificates.
        config: Optional :class:`SilkConfig` override. Per-parameter values
            take precedence over config defaults when explicitly provided.
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(
        self,
        profile: str = "chrome",
        proxy: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        verify_ssl: bool = True,
        config: SilkConfig | None = None,
    ) -> None:
        self._config = config or DEFAULT_CONFIG

        self._profile: BrowserProfile = get_profile(profile)
        self._proxy: str | None = proxy or self._config.proxy
        self._timeout: float = timeout
        self._max_retries: int = max_retries
        self._verify_ssl: bool = verify_ssl

        # Referer chain: the last fetched URL becomes the next referer.
        self._last_url: str | None = None

        # Lazily initialised session.
        self._session: AsyncSession | None = None

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def _ensure_session(self) -> AsyncSession:
        """Create the underlying curl_cffi session on first use."""
        if self._session is None:
            kwargs: dict[str, Any] = {
                "impersonate": self._profile.impersonate,
                "verify": self._verify_ssl,
                "timeout": self._timeout,
                "max_redirects": _MAX_REDIRECTS,
            }
            if self._proxy:
                kwargs["proxies"] = {
                    "http": self._proxy,
                    "https": self._proxy,
                }
            self._session = AsyncSession(**kwargs)
        return self._session

    async def close(self) -> None:
        """Close the underlying HTTP session and release resources."""
        if self._session is not None:
            await self._session.close()
            self._session = None

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    async def __aenter__(self) -> Client:
        self._ensure_session()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        await self.close()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def get(self, url: str, **kwargs: Any) -> FetchResult:
        """Send a GET request and return a :class:`FetchResult`.

        Args:
            url: The URL to request.
            **kwargs: Extra keyword arguments forwarded to
                :meth:`curl_cffi.requests.AsyncSession.get`.

        Returns:
            A populated :class:`FetchResult`.
        """
        return await self.request("GET", url, **kwargs)

    async def post(
        self,
        url: str,
        data: Any = None,
        json: Any = None,
        **kwargs: Any,
    ) -> FetchResult:
        """Send a POST request and return a :class:`FetchResult`.

        Args:
            url: The URL to request.
            data: Form-encoded body or raw bytes.
            json: JSON-serializable body (sets Content-Type automatically).
            **kwargs: Extra keyword arguments forwarded to
                :meth:`curl_cffi.requests.AsyncSession.post`.

        Returns:
            A populated :class:`FetchResult`.
        """
        return await self.request("POST", url, data=data, json=json, **kwargs)

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        data: Any = None,
        json: Any = None,
        **kwargs: Any,
    ) -> FetchResult:
        """Send an HTTP request with full impersonation and retry logic.

        This is the low-level workhorse: ``get()`` and ``post()`` are thin
        wrappers around it.  The method:

        1. Normalises the URL.
        2. Merges browser-profile headers with any caller-supplied headers.
        3. Injects the referer from the previous request.
        4. Applies a human-like delay if configured.
        5. Executes the request inside the retry loop.
        6. Checks the response for anti-bot blocks.
        7. Updates the referer chain.

        Args:
            method: HTTP method (``"GET"``, ``"POST"``, …).
            url: The URL to request.
            headers: Optional extra headers (merged over profile defaults).
            data: Optional request body (form or raw bytes).
            json: Optional JSON-serializable body.
            **kwargs: Extra keyword arguments forwarded to the session.

        Returns:
            A populated :class:`FetchResult`.

        Raises:
            FetchTimeoutError: If the request times out.
            TooManyRedirectsError: If the redirect limit is exceeded.
            BlockedError: If an anti-bot system blocks the request.
            FetchError: For any other transport-level failure.
        """
        url = normalize_url(url)
        session = self._ensure_session()

        # --- Headers --------------------------------------------------
        merged_headers = self._profile.build_headers(referer=self._last_url)
        if headers:
            merged_headers.update(headers)

        # --- Human delay ----------------------------------------------
        await human_delay(self._config.min_delay, self._config.max_delay)

        # --- Build the single-shot request callable -------------------
        async def _do_request() -> FetchResult:
            return await self._execute(
                session,
                method,
                url,
                headers=merged_headers,
                data=data,
                json=json,
                **kwargs,
            )

        # --- Retry wrapper --------------------------------------------
        result: FetchResult = await retry_async(
            _do_request,
            max_retries=self._max_retries,
            retry_on_status=self._config.retry_on_status,
            backoff_base=self._config.retry_backoff_base,
            backoff_max=self._config.retry_backoff_max,
            jitter=self._config.retry_jitter,
        )

        # --- Anti-bot check -------------------------------------------
        self._detect_block(result)

        # --- Update referer chain -------------------------------------
        self._last_url = result.final_url or result.url

        return result

    async def fetch(self, url: str, **kwargs: Any) -> Page:
        """Fetch a URL, process its HTML, and return a :class:`Page`.

        This is the highest-level convenience method.  It performs a GET
        request, then pipes the raw response through
        :class:`silk.content.ContentProcessor` to extract clean Markdown,
        metadata, links, and tables.

        Args:
            url: The URL to fetch.
            **kwargs: Extra keyword arguments forwarded to :meth:`get`.

        Returns:
            A fully populated :class:`Page` object.
        """
        result = await self.get(url, **kwargs)

        if not result.is_html:
            return Page(
                url=result.final_url or result.url,
                status_code=result.status_code,
                html=result.text,
                raw_text=result.text,
            )

        # Lazy import to break the circular dependency between
        # silk.client → silk.content → (potentially) silk.client.
        from silk.content import process_html

        page = process_html(result.text, url=result.final_url or result.url, status_code=result.status_code)
        return page

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _execute(
        self,
        session: AsyncSession,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        data: Any = None,
        json: Any = None,
        **kwargs: Any,
    ) -> FetchResult:
        """Execute a single HTTP request and translate the response.

        Converts curl_cffi-specific exceptions into the Silk exception
        hierarchy and wraps the raw response in a :class:`FetchResult`.
        """
        timer = Timer()
        try:
            with timer:
                response: Response = await session.request(
                    method,
                    url,
                    headers=headers,
                    data=data,
                    json=json,
                    **kwargs,
                )
        except CurlError as exc:
            error_msg = str(exc).lower()
            if "timeout" in error_msg or "timed out" in error_msg:
                raise FetchTimeoutError(
                    f"Request to {url} timed out after {self._timeout}s",
                    url=url,
                ) from exc
            if "too many redirects" in error_msg:
                raise TooManyRedirectsError(
                    f"Too many redirects for {url}",
                    url=url,
                ) from exc
            raise FetchError(
                f"Request to {url} failed: {exc}",
                url=url,
            ) from exc

        # Build the response headers dict (curl_cffi uses a multi-dict).
        resp_headers: dict[str, str] = {}
        if hasattr(response, "headers") and response.headers is not None:
            for key, value in response.headers.items():
                resp_headers[key.lower()] = value

        # Determine encoding and decode the body.
        encoding = response.charset or "utf-8"
        body: bytes = response.content if response.content is not None else b""
        try:
            text = body.decode(encoding, errors="replace")
        except (LookupError, UnicodeDecodeError):
            text = body.decode("utf-8", errors="replace")

        # Count redirects if the history is available.
        redirect_count = len(response.history) if hasattr(response, "history") and response.history else 0

        return FetchResult(
            url=url,
            status_code=response.status_code,
            headers=resp_headers,
            body=body,
            text=text,
            encoding=encoding,
            elapsed_ms=timer.elapsed_ms,
            redirect_count=redirect_count,
            final_url=str(response.url) if response.url else url,
        )

    # ------------------------------------------------------------------
    # Anti-bot detection
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_block(result: FetchResult) -> None:
        """Raise :class:`BlockedError` if the response looks like an anti-bot page.

        Detection heuristics (evaluated only on ``403`` and ``503`` responses,
        or when the body is suspiciously short):

        - **Cloudflare** challenge / turnstile / "Just a moment…" interstitial.
        - **DataDome** verification page.
        - **PerimeterX** human-check page.
        - Generic "access denied" / "verify you are human" messages.
        """
        # Only inspect responses that are likely blocks.
        if result.status_code not in (403, 503):
            return

        body = result.text
        if not body:
            return

        # Cloudflare
        for marker in _CLOUDFLARE_MARKERS:
            if marker.lower() in body.lower():
                raise BlockedError(
                    f"Cloudflare anti-bot block detected at {result.url}",
                    url=result.url,
                    status_code=result.status_code,
                )

        # DataDome
        for marker in _DATADOME_MARKERS:
            if marker.lower() in body.lower():
                raise BlockedError(
                    f"DataDome anti-bot block detected at {result.url}",
                    url=result.url,
                    status_code=result.status_code,
                )

        # PerimeterX
        for marker in _PERIMETERX_MARKERS:
            if marker.lower() in body.lower():
                raise BlockedError(
                    f"PerimeterX anti-bot block detected at {result.url}",
                    url=result.url,
                    status_code=result.status_code,
                )

        # Generic patterns
        for pattern in _GENERIC_BLOCK_PATTERNS:
            if pattern.search(body):
                raise BlockedError(
                    f"Anti-bot block detected at {result.url} "
                    f"(matched: {pattern.pattern!r})",
                    url=result.url,
                    status_code=result.status_code,
                )

    # ------------------------------------------------------------------
    # Repr
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        proxy_info = f", proxy={self._proxy!r}" if self._proxy else ""
        return (
            f"<silk.Client profile={self._profile.name!r}"
            f", timeout={self._timeout}{proxy_info}>"
        )
