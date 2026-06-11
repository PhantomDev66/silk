"""Content processing pipeline — HTML ➜ clean, LLM-ready :class:`Page`.

The pipeline steps are:

1. Parse raw HTML with *lxml*.
2. Extract metadata (title, author, description, date, OpenGraph, JSON-LD).
3. Clean the document with *readability-lxml* to strip boilerplate.
4. Convert the cleaned HTML to Markdown via *markdownify*.
5. Extract plain text as a fallback.
6. Classify the content type heuristically.
7. Resolve and collect every link on the page.
8. Convert ``<table>`` elements into lists of dicts.
9. Detect embedded SPA data (Next.js, Nuxt, generic ``__INITIAL_STATE__``).

All lxml / readability failures are wrapped in
:class:`~silk.exceptions.ContentError`.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any
from urllib.parse import urljoin

import lxml.html
import markdownify
from lxml import etree
from readability import Document as ReadabilityDocument

from silk.exceptions import ContentError
from silk.models import Page

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Regex helpers
# ---------------------------------------------------------------------------

# Matches common price patterns like $9.99, €12, ¥1,200, etc.
_PRICE_RE = re.compile(
    r"(?:[$€£¥₹])\s?\d[\d,]*(?:\.\d{2})?|"
    r"\d[\d,]*(?:\.\d{2})?\s?(?:USD|EUR|GBP)",
    re.IGNORECASE,
)

# Matches "add to cart" / "buy now" style call-to-actions.
_CART_RE = re.compile(
    r"add\s+to\s+(?:cart|bag|basket)|buy\s+now|purchase",
    re.IGNORECASE,
)

# Patterns for embedded SPA / SSR payloads.
_EMBEDDED_DATA_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("__NEXT_DATA__", re.compile(r"__NEXT_DATA__\s*=\s*({.+?})\s*;?\s*</script>", re.DOTALL)),
    ("__NUXT__", re.compile(r"__NUXT__\s*=\s*({.+?})\s*;?\s*</script>", re.DOTALL)),
    ("__INITIAL_STATE__", re.compile(r"__INITIAL_STATE__\s*=\s*({.+?})\s*;?\s*</script>", re.DOTALL)),
    ("__APP_STATE__", re.compile(r"__APP_STATE__\s*=\s*({.+?})\s*;?\s*</script>", re.DOTALL)),
]


# ---------------------------------------------------------------------------
# ContentProcessor
# ---------------------------------------------------------------------------


class ContentProcessor:
    """Stateless processor that turns raw HTML into a :class:`Page`.

    Usage::

        processor = ContentProcessor()
        page = processor.process(html_string, "https://example.com")
    """

    # ----- public API -------------------------------------------------------

    def process(self, html: str, url: str, status_code: int = 200) -> Page:
        """Run the full extraction pipeline and return a :class:`Page`.

        Parameters
        ----------
        html:
            Raw HTML string (may be empty or malformed).
        url:
            The canonical URL of the page — used for resolving relative links.
        status_code:
            HTTP status code associated with this response.

        Returns
        -------
        Page
            A fully populated page model.

        Raises
        ------
        ContentError
            If the HTML cannot be parsed at all.
        """
        if not html or not html.strip():
            return Page(url=url, status_code=status_code)

        tree = self._parse_html(html)

        metadata = self._extract_metadata(tree, url)
        title = metadata.pop("title", None)

        cleaned_html = self._extract_main_content(html)
        markdown = self._html_to_markdown(cleaned_html)
        raw_text = self._extract_raw_text(tree)

        content_type = self._detect_content_type(
            metadata=metadata,
            raw_text=raw_text,
            tree=tree,
        )

        links = self._extract_links(tree, url)
        tables = self._extract_tables(tree)
        embedded_data = self._extract_embedded_data(html)

        return Page(
            url=url,
            status_code=status_code,
            markdown=markdown,
            html=cleaned_html,
            title=title,
            content_type=content_type,
            metadata=metadata,
            links=links,
            tables=tables,
            raw_text=raw_text,
            embedded_data=embedded_data,
        )

    # ----- internal steps ---------------------------------------------------

    @staticmethod
    def _parse_html(html: str) -> lxml.html.HtmlElement:
        """Parse raw HTML into an lxml tree, raising :class:`ContentError` on failure."""
        try:
            return lxml.html.fromstring(html)
        except (etree.ParserError, etree.XMLSyntaxError, ValueError) as exc:
            raise ContentError(f"Failed to parse HTML: {exc}") from exc

    # -- metadata ------------------------------------------------------------

    @staticmethod
    def _extract_metadata(tree: lxml.html.HtmlElement, url: str) -> dict[str, Any]:
        """Extract structured metadata from ``<head>``.

        Keys returned (when available):
        ``title``, ``author``, ``description``, ``date``,
        ``og`` (dict of OpenGraph properties), ``json_ld`` (list of JSON-LD objects).
        """
        meta: dict[str, Any] = {}

        # --- title -----------------------------------------------------------
        # Priority: <title> tag, then og:title.
        title_el = tree.find(".//title")
        title = title_el.text_content().strip() if title_el is not None else None

        og_title = tree.xpath('//meta[@property="og:title"]/@content')
        if not title and og_title:
            title = og_title[0].strip()

        if title:
            meta["title"] = title

        # --- author ----------------------------------------------------------
        for attr_key, attr_val in [
            ("name", "author"),
            ("property", "article:author"),
        ]:
            els = tree.xpath(f'//meta[@{attr_key}="{attr_val}"]/@content')
            if els:
                meta["author"] = els[0].strip()
                break

        # --- description -----------------------------------------------------
        og_desc = tree.xpath('//meta[@property="og:description"]/@content')
        if og_desc:
            meta["description"] = og_desc[0].strip()
        else:
            meta_desc = tree.xpath('//meta[@name="description"]/@content')
            if meta_desc:
                meta["description"] = meta_desc[0].strip()

        # --- date ------------------------------------------------------------
        for attr_key, attr_val in [
            ("property", "article:published_time"),
            ("name", "date"),
            ("name", "pubdate"),
            ("name", "publish_date"),
            ("property", "article:modified_time"),
        ]:
            els = tree.xpath(f'//meta[@{attr_key}="{attr_val}"]/@content')
            if els:
                meta["date"] = els[0].strip()
                break

        # Also try <time datetime="..."> as a last resort.
        if "date" not in meta:
            time_els = tree.xpath("//time/@datetime")
            if time_els:
                meta["date"] = time_els[0].strip()

        # --- OpenGraph -------------------------------------------------------
        og: dict[str, str] = {}
        for el in tree.xpath('//meta[starts-with(@property, "og:")]'):
            prop = el.get("property", "")
            content = el.get("content", "").strip()
            if prop and content:
                # Strip the "og:" prefix for a cleaner dict.
                og[prop[3:]] = content
        if og:
            meta["og"] = og

        # --- JSON-LD ---------------------------------------------------------
        json_ld_scripts = tree.xpath('//script[@type="application/ld+json"]')
        json_ld_items: list[dict[str, Any]] = []
        for script in json_ld_scripts:
            raw = script.text_content().strip()
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    json_ld_items.extend(parsed)
                elif isinstance(parsed, dict):
                    json_ld_items.append(parsed)
            except (json.JSONDecodeError, ValueError):
                logger.debug("Skipping malformed JSON-LD block")
        if json_ld_items:
            meta["json_ld"] = json_ld_items

        return meta

    # -- main content --------------------------------------------------------

    @staticmethod
    def _extract_main_content(html: str) -> str:
        """Use *readability-lxml* to strip boilerplate and return the article HTML."""
        try:
            doc = ReadabilityDocument(html)
            return doc.summary() or ""
        except Exception as exc:  # noqa: BLE001 — readability may raise various errors
            raise ContentError(f"Readability extraction failed: {exc}") from exc

    # -- markdown conversion -------------------------------------------------

    @staticmethod
    def _html_to_markdown(html: str) -> str:
        """Convert HTML to Markdown with sensible defaults."""
        if not html:
            return ""
        try:
            md: str = markdownify.markdownify(
                html,
                heading_style="ATX",
                convert=["a", "p", "h1", "h2", "h3", "h4", "h5", "h6",
                         "ul", "ol", "li", "blockquote", "pre", "code",
                         "table", "thead", "tbody", "tr", "th", "td",
                         "strong", "em", "b", "i", "br", "hr"],
            )
            # Collapse excessive blank lines.
            md = re.sub(r"\n{3,}", "\n\n", md).strip()
            return md
        except Exception as exc:  # noqa: BLE001
            logger.warning("Markdown conversion failed, returning empty: %s", exc)
            return ""

    # -- raw text ------------------------------------------------------------

    @staticmethod
    def _extract_raw_text(tree: lxml.html.HtmlElement) -> str:
        """Extract visible plain text from the full document tree."""
        try:
            # Remove script and style elements before extracting text.
            for tag in tree.xpath("//script | //style"):
                tag.getparent().remove(tag)
            text: str = tree.text_content()
            # Normalise whitespace.
            text = re.sub(r"[ \t]+", " ", text)
            text = re.sub(r"\n{3,}", "\n\n", text)
            return text.strip()
        except Exception:  # noqa: BLE001
            return ""

    # -- content type detection ----------------------------------------------

    @staticmethod
    def _detect_content_type(
        *,
        metadata: dict[str, Any],
        raw_text: str,
        tree: lxml.html.HtmlElement,
    ) -> str:
        """Heuristically classify the page content type.

        Returns one of ``"article"``, ``"product"``, ``"listing"``, or ``"other"``.
        """
        text_lower = raw_text.lower()

        # --- product signals -------------------------------------------------
        has_price = bool(_PRICE_RE.search(raw_text))
        has_cart = bool(_CART_RE.search(text_lower))
        if has_price and has_cart:
            return "product"

        # Also check JSON-LD for Product schema.
        for ld in metadata.get("json_ld", []):
            if isinstance(ld, dict) and ld.get("@type", "").lower() == "product":
                return "product"

        # --- article signals -------------------------------------------------
        has_author = "author" in metadata
        has_date = "date" in metadata
        long_enough = len(raw_text) > 500  # noqa: PLR2004

        if (has_author or has_date) and long_enough:
            return "article"

        # Check JSON-LD for Article types.
        for ld in metadata.get("json_ld", []):
            if isinstance(ld, dict) and "article" in ld.get("@type", "").lower():
                return "article"

        # --- listing signals -------------------------------------------------
        # A listing page typically has many repeated similar link containers.
        list_items = tree.xpath(
            "//ul/li[.//a] | //ol/li[.//a] | //div[contains(@class,'item')] | //div[contains(@class,'card')]"
        )
        if len(list_items) >= 5:  # noqa: PLR2004
            return "listing"

        return "other"

    # -- links ---------------------------------------------------------------

    @staticmethod
    def _extract_links(tree: lxml.html.HtmlElement, base_url: str) -> list[str]:
        """Return a deduplicated list of absolute URLs found in ``<a href>`` tags."""
        seen: set[str] = set()
        links: list[str] = []

        for el in tree.xpath("//a[@href]"):
            href: str = el.get("href", "").strip()
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            absolute = urljoin(base_url, href)
            if absolute not in seen:
                seen.add(absolute)
                links.append(absolute)

        return links

    # -- tables --------------------------------------------------------------

    @staticmethod
    def _extract_tables(tree: lxml.html.HtmlElement) -> list[dict[str, Any]]:
        """Convert each ``<table>`` into a dict with ``headers`` and ``rows``.

        If the table has a ``<thead>`` (or the first ``<tr>`` contains ``<th>``
        elements), those become the headers.  Each subsequent row is a dict
        keyed by header name.  Tables without usable headers are stored with
        integer-indexed keys.
        """
        results: list[dict[str, Any]] = []

        for table in tree.xpath("//table"):
            headers: list[str] = []
            rows: list[dict[str, str]] = []

            # Attempt to extract headers from <thead> or first <tr> with <th>.
            thead_ths = table.xpath(".//thead//th")
            if thead_ths:
                headers = [th.text_content().strip() for th in thead_ths]
            else:
                first_row = table.xpath(".//tr[1]")
                if first_row:
                    ths = first_row[0].xpath(".//th")
                    if ths:
                        headers = [th.text_content().strip() for th in ths]

            # Determine which <tr> elements are data rows.
            all_trs = table.xpath(".//tr")
            data_trs = all_trs[1:] if headers else all_trs

            for tr in data_trs:
                cells = [td.text_content().strip() for td in tr.xpath(".//td")]
                if not cells:
                    continue
                if headers:
                    row = {
                        headers[i] if i < len(headers) else str(i): cell
                        for i, cell in enumerate(cells)
                    }
                else:
                    row = {str(i): cell for i, cell in enumerate(cells)}
                rows.append(row)

            if rows:
                results.append({"headers": headers, "rows": rows})

        return results

    # -- embedded SPA data ---------------------------------------------------

    @staticmethod
    def _extract_embedded_data(html: str) -> dict[str, Any]:
        """Detect and parse embedded SPA / SSR payloads.

        Looks for common patterns like ``__NEXT_DATA__``, ``__NUXT__``,
        ``window.__INITIAL_STATE__``, and ``window.__APP_STATE__`` inside
        ``<script>`` tags.
        """
        found: dict[str, Any] = {}

        for key, pattern in _EMBEDDED_DATA_PATTERNS:
            match = pattern.search(html)
            if not match:
                continue
            try:
                parsed = json.loads(match.group(1))
                found[key] = parsed
            except (json.JSONDecodeError, ValueError):
                logger.debug("Found %s marker but JSON was malformed", key)

        # Special-case: __NEXT_DATA__ is often in a dedicated <script id="__NEXT_DATA__">.
        if "__NEXT_DATA__" not in found:
            try:
                tree = lxml.html.fromstring(html)
                scripts = tree.xpath('//script[@id="__NEXT_DATA__"]')
                if scripts:
                    raw = scripts[0].text_content().strip()
                    if raw:
                        found["__NEXT_DATA__"] = json.loads(raw)
            except (etree.ParserError, json.JSONDecodeError, ValueError):
                pass

        return found


# ---------------------------------------------------------------------------
# Module-level convenience function
# ---------------------------------------------------------------------------

# Shared singleton — ContentProcessor is stateless so reuse is safe.
_default_processor = ContentProcessor()


def process_html(html: str, url: str, status_code: int = 200) -> Page:
    """Convenience wrapper around :meth:`ContentProcessor.process`.

    Parameters
    ----------
    html:
        Raw HTML string.
    url:
        Canonical URL (used for relative link resolution).
    status_code:
        HTTP status code.

    Returns
    -------
    Page
        Fully processed page object.
    """
    return _default_processor.process(html, url, status_code)
