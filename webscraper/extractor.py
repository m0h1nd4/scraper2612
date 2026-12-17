"""Extraction layer: parses raw HTML and extracts categorised absolute links."""

import logging

from bs4 import BeautifulSoup, Comment

from .models import ExtractedLinks, FetchedPage, Link
from .urls import categorise, make_link

logger = logging.getLogger(__name__)

EXCLUDED_COMMENT_HINTS = ("<!--", "<script", "<style")


class LinkExtractor:
    """Extracts images, videos, documents and other links from HTML."""

    def extract(self, fetched: FetchedPage) -> ExtractedLinks:
        """Parse the page's raw HTML and return categorised absolute links."""
        soup = BeautifulSoup(fetched.raw_html, "html.parser")
        for element in soup(["script", "style"]):
            element.decompose()

        links = ExtractedLinks()
        seen: set[str] = set()

        self._collect_media(soup, fetched.url, links, seen)
        self._collect_anchors(soup, fetched.url, links, seen)
        self._collect_comments(fetched.raw_html, fetched.url, links, seen)

        logger.info("extracted %s unique links from %s", links.total(), fetched.url)
        return links

    def _add(self, links: ExtractedLinks, seen: set[str],
             candidate: Link | None) -> None:
        if candidate is None or candidate.url in seen:
            return
        seen.add(candidate.url)
        bucket = getattr(links, categorise(candidate.url))
        bucket.append(candidate)

    def _collect_media(self, soup: BeautifulSoup, base_url: str,
                        links: ExtractedLinks, seen: set[str]) -> None:
        sources = [
            ("img", "src", "img[alt]"),
            ("img", "data-src", "img[data-src]"),
            ("source", "src", "source[src]"),
            ("video", "src", "video[src]"),
            ("video", "poster", "video[poster]"),
            ("audio", "src", "audio[src]"),
            ("iframe", "src", "iframe[src]"),
            ("embed", "src", "embed[src]"),
            ("object", "data", "object[data]"),
        ]
        for tag, attribute, label in sources:
            for element in soup.find_all(tag):
                raw = element.get(attribute) or element.get("data-src")
                context = element.get("alt") or element.get("title") or ""
                self._add(links, seen, make_link(base_url, raw, label, context))

    def _collect_anchors(self, soup: BeautifulSoup, base_url: str,
                         links: ExtractedLinks, seen: set[str]) -> None:
        for element in soup.find_all("a", href=True):
            self._add(links, seen,
                      make_link(base_url, element["href"], "a[href]",
                                element.get_text(" ", strip=True)[:200]))

    def _collect_comments(self, raw_html: str, base_url: str,
                          links: ExtractedLinks, seen: set[str]) -> None:
        """Recover links that appear inside HTML comments (common for JS pages)."""
        soup = BeautifulSoup(raw_html, "html.parser")
        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            import re
            for match in re.findall(r'https?://[^\s"\'<>]+', str(comment)):
                self._add(links, seen, make_link(base_url, match, "html-comment"))
