"""High-level scrape pipeline wiring fetcher, extractor and storage together."""

import logging

from .config import Settings
from .extractor import LinkExtractor
from .fetcher import Fetcher
from .models import ScrapedPage
from .storage import ScraperDatabase

logger = logging.getLogger(__name__)


class Scraper:
    """Coordinates a full scrape run for one URL."""

    def __init__(self, settings: Settings) -> None:
        self._fetcher = Fetcher(settings)
        self._extractor = LinkExtractor()
        self._database = ScraperDatabase(settings.database_path)

    def scrape(self, url: str) -> ScrapedPage:
        """Download, extract and persist one page; returns the result."""
        fetched = self._fetcher.fetch(url)
        logger.info("fetched %s (status %s, js=%s)",
                    fetched.url, fetched.status_code, fetched.javascript_rendered)
        scraped = ScrapedPage(fetched=fetched, links=self._extractor.extract(fetched))
        self._database.save_page(scraped)
        return scraped

    def close(self) -> None:
        self._database.close()
