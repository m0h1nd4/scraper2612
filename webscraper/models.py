"""Domain models shared between fetcher, extractor and storage layers."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Domain:
    domain: str
    registrable_domain: str
    id: int | None = None


@dataclass(frozen=True)
class FetchedPage:
    """Result of a single download."""

    url: str
    status_code: int
    raw_html: str
    user_agent: str
    javascript_rendered: bool
    content_hash: str
    fetched_at: datetime = field(default_factory=datetime.utcnow)


@dataclass(frozen=True)
class Link:
    """A single extracted link, resolved to an absolute URL."""

    url: str
    domain: str
    registrable_domain: str
    source: str
    context: str = ""


@dataclass(frozen=True)
class ExtractedLinks:
    """Links of a page grouped by category."""

    images: list[Link] = field(default_factory=list)
    videos: list[Link] = field(default_factory=list)
    documents: list[Link] = field(default_factory=list)
    others: list[Link] = field(default_factory=list)

    def total(self) -> int:
        return len(self.images) + len(self.videos) + len(self.documents) + len(self.others)


@dataclass(frozen=True)
class ScrapedPage:
    """Full result of a scrape run, handed over to storage."""

    fetched: FetchedPage
    links: ExtractedLinks
