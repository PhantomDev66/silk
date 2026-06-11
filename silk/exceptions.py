"""Silk exception hierarchy.

All Silk exceptions inherit from SilkError, so callers can catch
broad or narrow as needed::

    try:
        page = await client.fetch(url)
    except BlockedError:
        # anti-bot detection
    except FetchError:
        # any fetch failure
    except SilkError:
        # anything from Silk
"""

from __future__ import annotations


class SilkError(Exception):
    """Base exception for all Silk errors."""


# --- Fetch errors -----------------------------------------------------------

class FetchError(SilkError):
    """A request failed to complete successfully."""

    def __init__(self, message: str, url: str | None = None, status_code: int | None = None):
        self.url = url
        self.status_code = status_code
        super().__init__(message)


class BlockedError(FetchError):
    """The request was blocked by an anti-bot system (e.g. Cloudflare, DataDome)."""


class FetchTimeoutError(FetchError):
    """The request timed out."""


class TooManyRedirectsError(FetchError):
    """Too many redirects were followed."""


# --- Search errors -----------------------------------------------------------

class SearchError(SilkError):
    """A search operation failed."""


# --- Session errors ----------------------------------------------------------

class SessionError(SilkError):
    """A session operation failed (save, load, state management)."""


# --- Content errors ----------------------------------------------------------

class ContentError(SilkError):
    """Content processing failed (parsing, extraction, conversion)."""
