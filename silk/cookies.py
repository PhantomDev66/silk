"""Cookie management for persistent Silk sessions.

Provides a ``CookieJar`` that stores, serializes, and injects HTTP cookies.
Cookies are keyed by ``(domain, name)`` for unambiguous lookup across domains.

Supports:
- JSON and Netscape (``cookies.txt``) serialization formats.
- Parsing ``Set-Cookie`` response headers.
- Export to ``curl_cffi``-compatible structures.

Example::

    jar = CookieJar()
    jar.set("session", "abc123", domain="example.com")
    jar.export("/tmp/cookies.json")

    # Later …
    jar2 = CookieJar()
    jar2.import_from("/tmp/cookies.json")
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from email.utils import parsedate_to_datetime
from http.cookiejar import CookieJar as StdCookieJar
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse


# ---------------------------------------------------------------------------
# Cookie dataclass
# ---------------------------------------------------------------------------

@dataclass
class Cookie:
    """A single HTTP cookie with all standard attributes."""

    name: str
    value: str
    domain: str
    path: str = "/"
    secure: bool = False
    http_only: bool = False
    same_site: str = "Lax"
    expires: float | None = None  # Unix timestamp, ``None`` = session cookie

    @property
    def is_expired(self) -> bool:
        """Return ``True`` if the cookie has a set expiry in the past."""
        if self.expires is None:
            return False
        return time.time() > self.expires

    def to_dict(self) -> dict[str, Any]:
        """Serialize this cookie to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Cookie:
        """Deserialize a cookie from a plain dictionary."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


# ---------------------------------------------------------------------------
# CookieJar
# ---------------------------------------------------------------------------

class CookieJar:
    """Persistent cookie store keyed by ``(domain, name)``.

    Parameters
    ----------
    cookies : dict | None
        Optional pre-populated cookie mapping.  Keys are
        ``(domain, name)`` tuples; values are :class:`Cookie` instances.
    """

    def __init__(self, cookies: dict[tuple[str, str], Cookie] | None = None) -> None:
        self._cookies: dict[tuple[str, str], Cookie] = cookies or {}

    # -- Core mutation -------------------------------------------------------

    def set(
        self,
        name: str,
        value: str,
        domain: str,
        path: str = "/",
        secure: bool = False,
        http_only: bool = False,
        same_site: str = "Lax",
        expires: float | None = None,
    ) -> None:
        """Add or update a cookie in the jar.

        Parameters
        ----------
        name : str
            Cookie name.
        value : str
            Cookie value.
        domain : str
            Domain the cookie is scoped to (e.g. ``".example.com"``).
        path : str
            URL path scope.  Defaults to ``"/"``.
        secure : bool
            Restrict to HTTPS connections.
        http_only : bool
            Restrict to HTTP (no JavaScript access).
        same_site : str
            ``SameSite`` attribute — ``"Strict"``, ``"Lax"``, or ``"None"``.
        expires : float | None
            Unix timestamp for expiry.  ``None`` means session cookie.
        """
        cookie = Cookie(
            name=name,
            value=value,
            domain=domain,
            path=path,
            secure=secure,
            http_only=http_only,
            same_site=same_site,
            expires=expires,
        )
        self._cookies[(domain, name)] = cookie

    def get(self, name: str, domain: str | None = None) -> str | None:
        """Retrieve a cookie value by name, optionally scoped to a domain.

        If *domain* is ``None``, the first cookie matching *name* across all
        domains is returned.  Returns ``None`` when no match is found.
        """
        if domain is not None:
            cookie = self._cookies.get((domain, name))
            if cookie is not None and not cookie.is_expired:
                return cookie.value
            return None

        # Search all domains for the first match.
        for (d, n), cookie in self._cookies.items():
            if n == name and not cookie.is_expired:
                return cookie.value
        return None

    def delete(self, name: str, domain: str | None = None) -> None:
        """Remove a cookie by name.

        If *domain* is ``None``, **all** cookies with the given name across
        every domain are removed.
        """
        if domain is not None:
            self._cookies.pop((domain, name), None)
            return

        keys_to_remove = [
            key for key in self._cookies if key[1] == name
        ]
        for key in keys_to_remove:
            del self._cookies[key]

    def clear(self, domain: str | None = None) -> None:
        """Remove all cookies, optionally limited to a single domain.

        Parameters
        ----------
        domain : str | None
            If given, only cookies for this domain are cleared.
            If ``None``, the entire jar is emptied.
        """
        if domain is None:
            self._cookies.clear()
            return

        keys_to_remove = [
            key for key in self._cookies if key[0] == domain
        ]
        for key in keys_to_remove:
            del self._cookies[key]

    # -- Container protocol --------------------------------------------------

    def __len__(self) -> int:
        return len(self._cookies)

    def __iter__(self) -> Iterator[Cookie]:
        """Iterate over all cookies in the jar."""
        return iter(self._cookies.values())

    def __contains__(self, item: object) -> bool:
        """Check membership.

        Accepts:
        - ``str``: matches any cookie with that name.
        - ``tuple[str, str]``: matches ``(domain, name)``.
        - ``Cookie``: matches by ``(domain, name)`` key.
        """
        if isinstance(item, str):
            return any(name == item for (_, name) in self._cookies)
        if isinstance(item, tuple) and len(item) == 2:
            return item in self._cookies
        if isinstance(item, Cookie):
            return (item.domain, item.name) in self._cookies
        return False

    def __repr__(self) -> str:
        return f"CookieJar(cookies={len(self._cookies)})"

    # -- Serialization (dict) ------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Export the jar to a JSON-friendly dictionary.

        Returns a dict with a ``"cookies"`` key containing a list of
        cookie dicts, and a ``"version"`` key for forward-compatibility.
        """
        return {
            "version": 1,
            "cookies": [cookie.to_dict() for cookie in self._cookies.values()],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CookieJar:
        """Reconstruct a ``CookieJar`` from a dictionary previously
        produced by :meth:`to_dict`.
        """
        jar = cls()
        for entry in data.get("cookies", []):
            cookie = Cookie.from_dict(entry)
            jar._cookies[(cookie.domain, cookie.name)] = cookie
        return jar

    # -- File I/O (JSON + Netscape) ------------------------------------------

    def export(self, path: str | Path, format: str = "json") -> None:
        """Save cookies to disk.

        Parameters
        ----------
        path : str | Path
            Destination file path.
        format : str
            ``"json"`` (default) or ``"netscape"`` (``cookies.txt``).

        Raises
        ------
        ValueError
            If *format* is not recognized.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if format == "json":
            path.write_text(
                json.dumps(self.to_dict(), indent=2, default=str),
                encoding="utf-8",
            )
        elif format == "netscape":
            path.write_text(self._to_netscape(), encoding="utf-8")
        else:
            raise ValueError(
                f"Unknown cookie format {format!r}. Use 'json' or 'netscape'."
            )

    def import_from(self, path: str | Path) -> None:
        """Load cookies from a file, auto-detecting the format.

        JSON files are detected by attempting ``json.loads`` first; if that
        fails the file is parsed as Netscape ``cookies.txt``.

        Parameters
        ----------
        path : str | Path
            Source file path.

        Raises
        ------
        FileNotFoundError
            If the path does not exist.
        """
        path = Path(path)
        text = path.read_text(encoding="utf-8")

        try:
            data = json.loads(text)
            loaded = CookieJar.from_dict(data)
            self._cookies.update(loaded._cookies)
            return
        except (json.JSONDecodeError, TypeError, KeyError):
            pass

        # Fallback: Netscape cookies.txt
        self._parse_netscape(text)

    # -- Netscape helpers ----------------------------------------------------

    def _to_netscape(self) -> str:
        """Serialize to Netscape ``cookies.txt`` format."""
        lines = ["# Netscape HTTP Cookie File", "# https://curl.se/docs/http-cookies.html", ""]
        for cookie in self._cookies.values():
            # domain  include-subdomains  path  secure  expires  name  value
            subdomain = "TRUE" if cookie.domain.startswith(".") else "FALSE"
            secure = "TRUE" if cookie.secure else "FALSE"
            expires_str = str(int(cookie.expires)) if cookie.expires else "0"
            lines.append(
                "\t".join([
                    cookie.domain,
                    subdomain,
                    cookie.path,
                    secure,
                    expires_str,
                    cookie.name,
                    cookie.value,
                ])
            )
        return "\n".join(lines) + "\n"

    def _parse_netscape(self, text: str) -> None:
        """Parse Netscape ``cookies.txt`` content into the jar."""
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            parts = line.split("\t")
            if len(parts) < 7:
                continue

            domain, _subdomain, path, secure_str, expires_str, name, value = parts[:7]
            expires: float | None = None
            if expires_str and expires_str != "0":
                try:
                    expires = float(expires_str)
                except ValueError:
                    pass

            self.set(
                name=name,
                value=value,
                domain=domain,
                path=path,
                secure=secure_str.upper() == "TRUE",
                expires=expires,
            )

    # -- curl_cffi interop ---------------------------------------------------

    def to_curl_cffi(self) -> dict[str, str]:
        """Convert non-expired cookies to a flat ``{name: value}`` dict.

        ``curl_cffi`` accepts either a ``dict`` or a stdlib
        ``http.cookiejar.CookieJar``.  A dict is simpler and sufficient
        for the majority of use-cases.
        """
        return {
            cookie.name: cookie.value
            for cookie in self._cookies.values()
            if not cookie.is_expired
        }

    def to_stdlib_cookiejar(self) -> StdCookieJar:
        """Convert to a stdlib :class:`http.cookiejar.CookieJar`.

        Useful when ``curl_cffi`` requires the richer stdlib interface
        (e.g. for domain-scoped cookie filtering).
        """
        import http.cookiejar as hc

        jar = StdCookieJar()
        for cookie in self._cookies.values():
            if cookie.is_expired:
                continue
            mc = hc.Cookie(
                version=0,
                name=cookie.name,
                value=cookie.value,
                port=None,
                port_specified=False,
                domain=cookie.domain,
                domain_specified=bool(cookie.domain),
                domain_initial_dot=cookie.domain.startswith("."),
                path=cookie.path,
                path_specified=bool(cookie.path),
                secure=cookie.secure,
                expires=int(cookie.expires) if cookie.expires else None,
                discard=cookie.expires is None,
                comment=None,
                comment_url=None,
                rest={"HttpOnly": ""} if cookie.http_only else {},
            )
            jar.set_cookie(mc)
        return jar

    # -- Set-Cookie header parsing -------------------------------------------

    def from_response_headers(self, headers: dict[str, str], url: str) -> None:
        """Parse ``Set-Cookie`` headers from an HTTP response and merge
        the resulting cookies into this jar.

        Handles both single-value and multi-value header representations.
        For multi-value, callers may pass a *headers* dict whose
        ``Set-Cookie`` value contains multiple cookies separated by newlines
        (as some HTTP libraries do).

        Parameters
        ----------
        headers : dict[str, str]
            Response headers.  Only the ``Set-Cookie`` key is inspected.
        url : str
            The request URL — used as fallback domain when the ``Set-Cookie``
            header omits a ``Domain`` attribute.
        """
        parsed_url = urlparse(url)
        default_domain = parsed_url.hostname or parsed_url.netloc

        # Collect all Set-Cookie header values.  Headers may arrive under
        # different casings and some HTTP libraries concatenate multiple
        # Set-Cookie values with newlines or commas (though comma separation
        # is ambiguous with ``Expires``).
        raw_values: list[str] = []
        for key, val in headers.items():
            if key.lower() == "set-cookie":
                # Split on newlines — never on commas to avoid breaking
                # ``Expires=Thu, 01 Jan 2026 …`` timestamps.
                raw_values.extend(val.split("\n"))

        for raw in raw_values:
            raw = raw.strip()
            if not raw:
                continue
            self._parse_set_cookie(raw, default_domain)

    def _parse_set_cookie(self, header: str, default_domain: str) -> None:
        """Parse a single ``Set-Cookie`` header value."""
        parts = header.split(";")
        if not parts:
            return

        # First segment is always ``name=value``.
        name_value = parts[0].strip()
        eq_idx = name_value.find("=")
        if eq_idx < 0:
            return
        name = name_value[:eq_idx].strip()
        value = name_value[eq_idx + 1 :].strip()

        if not name:
            return

        # Parse attributes.
        domain = default_domain
        path = "/"
        secure = False
        http_only = False
        same_site = "Lax"
        expires: float | None = None

        for attr in parts[1:]:
            attr = attr.strip()
            if not attr:
                continue

            if "=" in attr:
                attr_name, _, attr_value = attr.partition("=")
                attr_name = attr_name.strip().lower()
                attr_value = attr_value.strip()
            else:
                attr_name = attr.strip().lower()
                attr_value = ""

            if attr_name == "domain":
                domain = attr_value.lstrip(".")
                # Prefix with dot for sub-domain matching per RFC 6265.
                if not domain.startswith("."):
                    domain = "." + domain
            elif attr_name == "path":
                path = attr_value or "/"
            elif attr_name == "secure":
                secure = True
            elif attr_name == "httponly":
                http_only = True
            elif attr_name == "samesite":
                same_site = attr_value.capitalize() if attr_value else "Lax"
            elif attr_name == "expires":
                expires = self._parse_expires(attr_value)
            elif attr_name == "max-age":
                try:
                    expires = time.time() + int(attr_value)
                except ValueError:
                    pass

        self.set(
            name=name,
            value=value,
            domain=domain,
            path=path,
            secure=secure,
            http_only=http_only,
            same_site=same_site,
            expires=expires,
        )

    @staticmethod
    def _parse_expires(value: str) -> float | None:
        """Best-effort parse of an HTTP-date ``Expires`` attribute."""
        if not value:
            return None
        try:
            dt = parsedate_to_datetime(value)
            return dt.timestamp()
        except (ValueError, TypeError):
            pass
        return None

    # -- Cookie selection for requests ---------------------------------------

    def cookies_for_url(self, url: str) -> dict[str, str]:
        """Return a ``{name: value}`` dict of cookies applicable to *url*.

        Performs domain and path matching per RFC 6265 §5.4 (simplified).
        """
        parsed = urlparse(url)
        hostname = parsed.hostname or ""
        req_path = parsed.path or "/"

        matched: dict[str, str] = {}
        for cookie in self._cookies.values():
            if cookie.is_expired:
                continue
            if not self._domain_matches(hostname, cookie.domain):
                continue
            if not req_path.startswith(cookie.path):
                continue
            if cookie.secure and parsed.scheme != "https":
                continue
            matched[cookie.name] = cookie.value
        return matched

    @staticmethod
    def _domain_matches(hostname: str, cookie_domain: str) -> bool:
        """Check if *hostname* matches *cookie_domain* per RFC 6265."""
        # Exact match (with or without leading dot).
        cd = cookie_domain.lstrip(".")
        if hostname == cd:
            return True
        # Sub-domain match.
        if hostname.endswith("." + cd):
            return True
        return False
