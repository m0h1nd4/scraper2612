"""Downloader layer: fetches raw page source with a fake user agent and
can render JavaScript-heavy pages via Playwright when requested."""

import hashlib
import logging

import requests
from fake_useragent import UserAgent

from .config import Settings
from .models import FetchedPage

logger = logging.getLogger(__name__)


class FetchError(RuntimeError):
    """Raised when a page could not be downloaded at all."""


class Fetcher:
    """Downloads the raw source code of a page."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session = requests.Session()
        try:
            self._agent = UserAgent()
        except Exception:
            logger.warning("fake-useragent offline data unavailable, using fallback agent")
            self._agent = None

    def _user_agent(self) -> str:
        if self._agent is not None:
            try:
                return self._agent.random
            except Exception:
                pass
        return (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        )

    def fetch(self, url: str) -> FetchedPage:
        """Download *url* and return a FetchedPage with the raw source."""
        if self._settings.render_javascript:
            return self._fetch_rendered(url)
        return self._fetch_plain(url)

    def _fetch_plain(self, url: str) -> FetchedPage:
        user_agent = self._user_agent()
        headers = {"User-Agent": user_agent, **self._settings.extra_headers}
        try:
            response = self._session.get(
                url,
                headers=headers,
                timeout=self._settings.request_timeout,
                verify=self._settings.verify_tls,
            )
        except requests.RequestException as error:
            raise FetchError(f"request failed: {error}") from error
        return FetchedPage(
            url=str(response.url),
            status_code=response.status_code,
            raw_html=response.text,
            user_agent=user_agent,
            javascript_rendered=False,
            content_hash=hashlib.sha256(response.content).hexdigest(),
        )

    def _fetch_rendered(self, url: str) -> FetchedPage:
        """Render the page in a real browser so JavaScript content is included."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise FetchError(
                "JavaScript rendering requires Playwright. Install it with "
                "'pip install playwright && playwright install chromium'."
            ) from error

        user_agent = self._user_agent()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(user_agent=user_agent)
            try:
                page = browser.new_page(ignore_https_errors=not self._settings.verify_tls)
                response = page.goto(url, wait_until="networkidle",
                                      timeout=self._settings.render_timeout_ms)
                raw_html = page.content()
                status_code = response.status if response else 0
            finally:
                browser.close()

        return FetchedPage(
            url=url,
            status_code=status_code,
            raw_html=raw_html,
            user_agent=user_agent,
            javascript_rendered=True,
            content_hash=hashlib.sha256(raw_html.encode("utf-8", "replace")).hexdigest(),
        )
