"""Browser fingerprint profiles for TLS impersonation.

Each profile defines the exact headers, order, and client hints that a real
browser would send. curl_cffi handles the TLS-level fingerprint (JA3, ALPN,
cipher suites); this module handles the HTTP-level fingerprint.

Profiles use the generic aliases (e.g. "chrome") when possible, which
auto-update to the latest fingerprint in curl_cffi.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BrowserProfile:
    """A complete browser fingerprint profile."""

    name: str
    impersonate: str  # curl_cffi impersonation target
    user_agent: str
    platform: str  # "windows", "macos", "linux", "ios"
    sec_ch_ua: str | None = None
    sec_ch_ua_mobile: str = "?0"
    sec_ch_ua_platform: str = '"Windows"'
    viewport: tuple[int, int] = (1920, 1080)

    def build_headers(self, referer: str | None = None) -> dict[str, str]:
        """Build an ordered dict of headers matching this browser profile.

        Header order matters — anti-bot systems check it. The order here
        matches what each real browser sends.
        """
        headers: dict[str, str] = {}

        # Common headers in Chrome-like order
        headers["Accept"] = (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,image/apng,*/*;q=0.8"
        )
        headers["Accept-Language"] = "en-US,en;q=0.9"
        headers["Accept-Encoding"] = "gzip, deflate, br, zstd"
        headers["Cache-Control"] = "max-age=0"

        if self.sec_ch_ua:
            headers["Sec-CH-UA"] = self.sec_ch_ua
            headers["Sec-CH-UA-Mobile"] = self.sec_ch_ua_mobile
            headers["Sec-CH-UA-Platform"] = self.sec_ch_ua_platform

        headers["Sec-Fetch-Dest"] = "document"
        headers["Sec-Fetch-Mode"] = "navigate"
        headers["Sec-Fetch-Site"] = "none" if not referer else "same-origin"
        headers["Sec-Fetch-User"] = "?1"

        if referer:
            headers["Referer"] = referer

        headers["Upgrade-Insecure-Requests"] = "1"
        headers["User-Agent"] = self.user_agent

        return headers


# ---------------------------------------------------------------------------
# Built-in profiles
# ---------------------------------------------------------------------------

CHROME_WIN = BrowserProfile(
    name="chrome",
    impersonate="chrome",
    user_agent=(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    platform="windows",
    sec_ch_ua='"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    sec_ch_ua_mobile="?0",
    sec_ch_ua_platform='"Windows"',
)

CHROME_MACOS = BrowserProfile(
    name="chrome_macos",
    impersonate="chrome",
    user_agent=(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    platform="macos",
    sec_ch_ua='"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    sec_ch_ua_mobile="?0",
    sec_ch_ua_platform='"macOS"',
)

FIREFOX_WIN = BrowserProfile(
    name="firefox_win",
    impersonate="firefox",
    user_agent=(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) "
        "Gecko/20100101 Firefox/125.0"
    ),
    platform="windows",
    sec_ch_ua=None,  # Firefox doesn't send Sec-CH-UA
    sec_ch_ua_platform='"Windows"',
)

FIREFOX_MACOS = BrowserProfile(
    name="firefox_macos",
    impersonate="firefox",
    user_agent=(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:125.0) "
        "Gecko/20100101 Firefox/125.0"
    ),
    platform="macos",
    sec_ch_ua=None,
    sec_ch_ua_platform='"macOS"',
)

FIREFOX_LINUX = BrowserProfile(
    name="firefox_linux",
    impersonate="firefox",
    user_agent=(
        "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) "
        "Gecko/20100101 Firefox/125.0"
    ),
    platform="linux",
    sec_ch_ua=None,
    sec_ch_ua_platform='"Linux"',
)

CHROME_LINUX = BrowserProfile(
    name="chrome_linux",
    impersonate="chrome",
    user_agent=(
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    platform="linux",
    sec_ch_ua='"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    sec_ch_ua_mobile="?0",
    sec_ch_ua_platform='"Linux"',
)

CHROME_ANDROID = BrowserProfile(
    name="chrome_android",
    impersonate="chrome",
    user_agent=(
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
    ),
    platform="android",
    sec_ch_ua='"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    sec_ch_ua_mobile="?1",
    sec_ch_ua_platform='"Android"',
    viewport=(360, 800),
)

SAFARI_MACOS = BrowserProfile(
    name="safari",
    impersonate="safari",
    user_agent=(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) "
        "Version/17.4 Safari/605.1.15"
    ),
    platform="macos",
    sec_ch_ua=None,  # Safari doesn't send Sec-CH-UA
    sec_ch_ua_platform='"macOS"',
)

SAFARI_IOS = BrowserProfile(
    name="safari_ios",
    impersonate="safari_ios",
    user_agent=(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) "
        "Version/17.4 Mobile/15E148 Safari/604.1"
    ),
    platform="ios",
    sec_ch_ua=None,
    sec_ch_ua_mobile="?1",
    sec_ch_ua_platform='"iOS"',
    viewport=(390, 844),
)


# ---------------------------------------------------------------------------
# Profile registry
# ---------------------------------------------------------------------------

PROFILES: dict[str, BrowserProfile] = {
    "chrome": CHROME_WIN,
    "chrome_win": CHROME_WIN,
    "chrome_macos": CHROME_MACOS,
    "chrome_linux": CHROME_LINUX,
    "chrome_android": CHROME_ANDROID,
    "firefox": FIREFOX_WIN,
    "firefox_win": FIREFOX_WIN,
    "firefox_macos": FIREFOX_MACOS,
    "firefox_linux": FIREFOX_LINUX,
    "safari": SAFARI_MACOS,
    "safari_macos": SAFARI_MACOS,
    "safari_ios": SAFARI_IOS,
}


def get_profile(name: str = "chrome") -> BrowserProfile:
    """Get a browser profile by name.

    Args:
        name: Profile name. One of: chrome, chrome_win, chrome_macos,
              firefox, firefox_win, safari, safari_macos, safari_ios.

    Returns:
        The matching BrowserProfile.

    Raises:
        ValueError: If the profile name is not recognized.
    """
    profile = PROFILES.get(name.lower())
    if profile is None:
        available = ", ".join(sorted(PROFILES.keys()))
        raise ValueError(f"Unknown profile {name!r}. Available: {available}")
    return profile


def list_profiles() -> list[str]:
    """Return a sorted list of available profile names."""
    return sorted(PROFILES.keys())
