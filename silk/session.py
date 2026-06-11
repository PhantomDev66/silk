"""Persistent HTTP session with cookie and header management.

A :class:`Session` wraps an internal ``Client`` (lazily imported) and
synchronizes a :class:`~silk.cookies.CookieJar` before and after every
request.  Sessions can be serialized to JSON so that login state survives
across process restarts.

Example::

    async with Session(profile="chrome") as session:
        await session.get("https://example.com/login")
        await session.post("https://example.com/login", data={"user": "…"})
        session.save("session.json")

    # Later …
    session = Session.load("session.json")
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from silk.config import DEFAULT_CONFIG, SilkConfig
from silk.cookies import CookieJar
from silk.exceptions import SessionError
from silk.models import FetchResult
from silk.profiles import get_profile


class Session:
    """A persistent HTTP session with automatic cookie management.

    Parameters
    ----------
    profile : str
        Browser profile name (see :func:`silk.profiles.get_profile`).
    proxy : str | None
        Optional HTTP/SOCKS proxy URL.
    config : SilkConfig | None
        Client configuration.  Uses :data:`~silk.config.DEFAULT_CONFIG` when
        ``None``.
    headers : dict[str, str] | None
        Extra headers merged into every request (on top of profile headers).
    """

    def __init__(
        self,
        profile: str = "chrome",
        proxy: str | None = None,
        config: SilkConfig | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._profile_name: str = profile
        self._profile = get_profile(profile)
        self._proxy: str | None = proxy
        self._config: SilkConfig = config or DEFAULT_CONFIG

        self.cookies: CookieJar = CookieJar()
        """Public cookie jar — read, modify, or replace as needed."""

        self.headers: dict[str, str] = headers or {}
        """Extra headers sent with every request."""

        self.history: list[FetchResult] = []
        """Chronological list of every response received through this session."""

        self._client: Any = None  # Lazy-initialized Client instance
        self._closed: bool = False

    # -- Lazy client ---------------------------------------------------------

    def _ensure_client(self) -> Any:
        """Create the internal ``Client`` on first use.

        The import is deferred to avoid circular dependencies (``Client``
        may itself import session-related helpers).
        """
        if self._client is None:
            from silk.client import Client  # noqa: WPS433 — lazy by design

            self._client = Client(
                profile=self._profile_name,
                proxy=self._proxy,
                config=self._config,
            )
        return self._client

    # -- Request helpers -----------------------------------------------------

    async def get(self, url: str, **kwargs: Any) -> FetchResult:
        """Send a GET request through the session.

        Cookies from the jar are injected into the request headers and any
        ``Set-Cookie`` response headers are merged back into the jar
        afterwards.

        Parameters
        ----------
        url : str
            Target URL.
        **kwargs
            Passed directly to the internal ``Client.get``.

        Returns
        -------
        FetchResult
            The raw HTTP response wrapper.
        """
        return await self._request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> FetchResult:
        """Send a POST request through the session.

        Same cookie synchronization as :meth:`get`.

        Parameters
        ----------
        url : str
            Target URL.
        **kwargs
            Passed directly to the internal ``Client.post``.  Accepts
            ``data``, ``json``, ``headers``, etc.

        Returns
        -------
        FetchResult
            The raw HTTP response wrapper.
        """
        return await self._request("POST", url, **kwargs)

    async def fetch(self, url: str, process: bool = True, **kwargs: Any) -> Any:
        """Fetch a URL with optional content processing.

        Delegates to the internal ``Client.fetch`` when *process* is
        ``True``, otherwise behaves like :meth:`get`.

        Parameters
        ----------
        url : str
            Target URL.
        process : bool
            If ``True``, use the client's full fetch-and-process pipeline.
        **kwargs
            Forwarded to the underlying client method.

        Returns
        -------
        FetchResult | Page
            The raw or processed response.
        """
        result = await self._request("GET", url, **kwargs)
        if process:
            from silk.content import process_html
            
            if not result.is_html:
                from silk.models import Page
                return Page(
                    url=result.final_url or result.url,
                    status_code=result.status_code,
                    html=result.text,
                    raw_text=result.text,
                )
            
            page = process_html(result.text, url=result.final_url or result.url, status_code=result.status_code)
            
            # Since flow assertions need history, we will just use result text directly in flow engine
            # but we return the Page.
            return page
            
        return result

    async def _request(self, method: str, url: str, **kwargs: Any) -> FetchResult:
        """Unified request dispatcher with cookie synchronization.

        1. Injects matching cookies into request headers.
        2. Delegates to the internal ``Client``.
        3. Extracts ``Set-Cookie`` from response and updates the jar.
        4. Appends the response to :attr:`history`.
        """
        self._check_closed()
        client = self._ensure_client()

        # ---- Pre-request: inject cookies & headers ----
        request_headers: dict[str, str] = {}
        request_headers.update(self.headers)

        cookie_dict = self.cookies.cookies_for_url(url)
        if cookie_dict:
            cookie_header = "; ".join(f"{k}={v}" for k, v in cookie_dict.items())
            # Merge with any existing Cookie header from kwargs.
            existing = kwargs.get("headers", {}).get("Cookie", "")
            if existing:
                cookie_header = f"{existing}; {cookie_header}"
            request_headers["Cookie"] = cookie_header

        # Merge caller-supplied headers on top.
        caller_headers = kwargs.pop("headers", {})
        request_headers.update(caller_headers)
        kwargs["headers"] = request_headers

        # ---- Dispatch ----
        if method == "FETCH":
            result = await client.fetch(url, **kwargs)
        elif method == "POST":
            result = await client.post(url, **kwargs)
        else:
            result = await client.get(url, **kwargs)

        # ---- Post-request: harvest cookies ----
        if isinstance(result, FetchResult):
            self.cookies.from_response_headers(result.headers, url)
            self.history.append(result)

        return result

    # -- Persistence ---------------------------------------------------------

    def save(self, path: str | Path) -> None:
        """Serialize session state to a JSON file.

        Saves:
        - Cookie jar contents
        - Extra headers
        - Profile name and proxy
        - History metadata (URL, status, timestamp — bodies are omitted to
          keep the file small)

        Parameters
        ----------
        path : str | Path
            Destination file path.

        Raises
        ------
        SessionError
            If serialization fails.
        """
        path = Path(path)
        try:
            state = {
                "version": 1,
                "profile": self._profile_name,
                "proxy": self._proxy,
                "headers": self.headers,
                "cookies": self.cookies.to_dict(),
                "history": [
                    {
                        "url": r.url,
                        "final_url": r.final_url,
                        "status_code": r.status_code,
                        "elapsed_ms": r.elapsed_ms,
                    }
                    for r in self.history
                ],
                "saved_at": time.time(),
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(state, indent=2, default=str),
                encoding="utf-8",
            )
        except Exception as exc:
            raise SessionError(f"Failed to save session to {path}: {exc}") from exc

    @classmethod
    def load(cls, path: str | Path) -> Session:
        """Restore a session from a JSON file previously created by
        :meth:`save`.

        Parameters
        ----------
        path : str | Path
            Source file path.

        Returns
        -------
        Session
            A new session with the restored state.

        Raises
        ------
        SessionError
            If the file is missing or malformed.
        """
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise SessionError(f"Session file not found: {path}") from exc
        except json.JSONDecodeError as exc:
            raise SessionError(f"Malformed session file {path}: {exc}") from exc

        session = cls(
            profile=data.get("profile", "chrome"),
            proxy=data.get("proxy"),
            headers=data.get("headers"),
        )
        session.cookies = CookieJar.from_dict(data.get("cookies", {}))

        # Restore lightweight history metadata.
        for entry in data.get("history", []):
            session.history.append(
                FetchResult(
                    url=entry.get("url", ""),
                    final_url=entry.get("final_url", ""),
                    status_code=entry.get("status_code", 0),
                    elapsed_ms=entry.get("elapsed_ms", 0.0),
                )
            )

        return session

    # -- Context manager (async) ---------------------------------------------

    async def __aenter__(self) -> Session:
        """Enter the async context — the session is ready to use."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any | None,
    ) -> None:
        """Exit the async context — close the underlying client."""
        await self.close()

    async def close(self) -> None:
        """Release resources held by the internal client."""
        if self._client is not None:
            close_fn = getattr(self._client, "close", None)
            if close_fn is not None:
                result = close_fn()
                # Support both sync and async close.
                if hasattr(result, "__await__"):
                    await result
            self._client = None
        self._closed = True

    # -- Internals -----------------------------------------------------------

    def _check_closed(self) -> None:
        """Raise if the session has been closed."""
        if self._closed:
            raise SessionError("Session is closed. Create a new Session instance.")

    def __repr__(self) -> str:
        status = "closed" if self._closed else "open"
        return (
            f"Session(profile={self._profile_name!r}, "
            f"cookies={len(self.cookies)}, "
            f"history={len(self.history)}, "
            f"status={status!r})"
        )
