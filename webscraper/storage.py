"""Storage layer: a normalised SQLite schema linking pages, domains and links."""

import logging
import sqlite3
from contextlib import contextmanager

from .models import Domain, FetchedPage, Link, ScrapedPage
from .urls import domain_of

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS domains (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    domain             TEXT NOT NULL UNIQUE,
    registrable_domain TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pages (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    url                TEXT NOT NULL UNIQUE,
    domain_id          INTEGER NOT NULL REFERENCES domains(id),
    fetched_at         TEXT NOT NULL,
    status_code        INTEGER NOT NULL,
    content_hash       TEXT NOT NULL,
    user_agent         TEXT NOT NULL,
    javascript_rendered INTEGER NOT NULL DEFAULT 0,
    raw_html           TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pages_domain ON pages(domain_id);

CREATE TABLE IF NOT EXISTS images (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id    INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    domain_id  INTEGER NOT NULL REFERENCES domains(id),
    url        TEXT NOT NULL,
    source     TEXT NOT NULL,
    context    TEXT NOT NULL DEFAULT '',
    UNIQUE (page_id, url)
);
CREATE INDEX IF NOT EXISTS idx_images_domain ON images(domain_id);

CREATE TABLE IF NOT EXISTS videos (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id    INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    domain_id  INTEGER NOT NULL REFERENCES domains(id),
    url        TEXT NOT NULL,
    source     TEXT NOT NULL,
    context    TEXT NOT NULL DEFAULT '',
    UNIQUE (page_id, url)
);
CREATE INDEX IF NOT EXISTS idx_videos_domain ON videos(domain_id);

CREATE TABLE IF NOT EXISTS documents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id    INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    domain_id  INTEGER NOT NULL REFERENCES domains(id),
    url        TEXT NOT NULL,
    source     TEXT NOT NULL,
    context    TEXT NOT NULL DEFAULT '',
    UNIQUE (page_id, url)
);
CREATE INDEX IF NOT EXISTS idx_documents_domain ON documents(domain_id);

CREATE TABLE IF NOT EXISTS other_links (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id    INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    domain_id  INTEGER NOT NULL REFERENCES domains(id),
    url        TEXT NOT NULL,
    source     TEXT NOT NULL,
    context    TEXT NOT NULL DEFAULT '',
    UNIQUE (page_id, url)
);
CREATE INDEX IF NOT EXISTS idx_other_links_domain ON other_links(domain_id);
"""

LINK_TABLES = {"images": "images", "videos": "videos",
               "documents": "documents", "others": "other_links"}


class ScraperDatabase:
    """Owns the SQLite connection and all persistence logic."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._connection: sqlite3.Connection | None = None

    @contextmanager
    def connect(self):
        if self._connection is None:
            self._connection = sqlite3.connect(self._path)
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.executescript(SCHEMA)
        yield self._connection
        self._connection.commit()

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def save_page(self, scraped: ScrapedPage) -> int:
        """Persist a scraped page with all its links, return the page id."""
        fetched, extracted = scraped.fetched, scraped.links
        with self.connect() as connection:
            page_domain = domain_of(fetched.url)
            page_domain_id = self._get_or_create_domain(
                connection, page_domain[0], page_domain[1])
            cursor = connection.execute(
                """
                INSERT INTO pages (url, domain_id, fetched_at, status_code,
                                   content_hash, user_agent,
                                   javascript_rendered, raw_html)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    fetched_at = excluded.fetched_at,
                    status_code = excluded.status_code,
                    content_hash = excluded.content_hash,
                    user_agent = excluded.user_agent,
                    javascript_rendered = excluded.javascript_rendered,
                    raw_html = excluded.raw_html
                """,
                (fetched.url, page_domain_id, fetched.fetched_at.isoformat(),
                 fetched.status_code, fetched.content_hash, fetched.user_agent,
                 int(fetched.javascript_rendered), fetched.raw_html),
            )
            page_id = cursor.lastrowid

            inserted = 0
            for category, bucket in (
                ("images", extracted.images),
                ("videos", extracted.videos),
                ("documents", extracted.documents),
                ("others", extracted.others),
            ):
                inserted += self._insert_links(
                    connection, LINK_TABLES[category], page_id, bucket)
            logger.info("stored page %s with %s links", fetched.url, inserted)
            return page_id

    def _insert_links(self, connection: sqlite3.Connection,
                      table: str, page_id: int, links: list[Link]) -> int:
        inserted = 0
        for link in links:
            domain_id = self._get_or_create_domain(
                connection, link.domain, link.registrable_domain)
            cursor = connection.execute(
                f"INSERT OR IGNORE INTO {table} "
                "(page_id, domain_id, url, source, context) VALUES (?, ?, ?, ?, ?)",
                (page_id, domain_id, link.url, link.source, link.context),
            )
            inserted += cursor.rowcount
        return inserted

    def _get_or_create_domain(self, connection: sqlite3.Connection,
                              domain: str, registrable_domain: str) -> int:
        connection.execute(
            "INSERT OR IGNORE INTO domains (domain, registrable_domain) VALUES (?, ?)",
            (domain, registrable_domain),
        )
        row = connection.execute(
            "SELECT id FROM domains WHERE domain = ?", (domain,)).fetchone()
        return int(row[0])

    def links_by_registrable_domain(self, registrable_domain: str) -> dict[str, list[tuple]]:
        """Return all stored links belonging to one registrable domain."""
        result: dict[str, list[tuple]] = {}
        with self.connect() as connection:
            for category, table in LINK_TABLES.items():
                result[category] = connection.execute(
                    f"""
                    SELECT l.url, l.source, l.context, p.url AS page_url
                    FROM {table} l
                    JOIN domains d ON d.id = l.domain_id
                    JOIN pages p ON p.id = l.page_id
                    WHERE d.registrable_domain = ?
                    ORDER BY l.url
                    """,
                    (registrable_domain.lower(),),
                ).fetchall()
        return result

    def domain_summary(self) -> list[tuple]:
        """Return (registrable_domain, image, video, document, other) counts."""
        with self.connect() as connection:
            counts = {}
            for category, table in LINK_TABLES.items():
                for registrable, count in connection.execute(
                    f"""
                    SELECT d.registrable_domain, COUNT(*)
                    FROM {table} l JOIN domains d ON d.id = l.domain_id
                    GROUP BY d.registrable_domain
                    """
                ):
                    counts.setdefault(registrable, {})[category] = count
            rows = [
                (registrable,
                 counts[registrable].get("images", 0),
                 counts[registrable].get("videos", 0),
                 counts[registrable].get("documents", 0),
                 counts[registrable].get("others", 0))
                for registrable in sorted(counts)
            ]
            return rows
