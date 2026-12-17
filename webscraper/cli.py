"""Command line interface for the webscraper package."""

import argparse
import logging
import sys

from .config import Settings
from .scraper import Scraper
from .storage import ScraperDatabase
from . import __version__


def _prompt_for_url() -> str:
    url = input("Bitte URL eingeben (z.B. https://example.com): ").strip()
    if not url:
        raise SystemExit("Keine URL angegeben.")
    return url


def _normalise_input_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return f"https://{url}"
    return url


def _build_settings(args: argparse.Namespace) -> Settings:
    return Settings(
        database_path=args.db,
        render_javascript=args.render_js,
        request_timeout=args.timeout,
        verify_tls=not args.insecure,
    )


def _common_parser() -> argparse.ArgumentParser:
    """Shared options, usable before or after the subcommand."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--db", default="scraper.db",
                        help="Pfad zur SQLite-Datenbank (Standard: scraper.db)")
    parser.add_argument("--timeout", type=int, default=30,
                        help="HTTP-Timeout in Sekunden (Standard: 30)")
    parser.add_argument("--render-js", action="store_true",
                        help="JavaScript-Seiten mit Playwright rendern (JS-Inhalt erwischen)")
    parser.add_argument("--insecure", action="store_true",
                        help="TLS-Zertifikatsprüfung deaktivieren")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Ausführliche Logausgabe")
    return parser


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )


def _run_scrape(args: argparse.Namespace) -> int:
    url = args.url if args.url else _prompt_for_url()
    settings = _build_settings(args)
    scraper = Scraper(settings)
    try:
        scraped = scraper.scrape(_normalise_input_url(url))
    except Exception as error:
        logging.getLogger(__name__).error("Scrape fehlgeschlagen: %s", error)
        return 1
    finally:
        scraper.close()
    links = scraped.links
    print(f"\nSeite gespeichert: {scraped.fetched.url}")
    print(f"Status: {scraped.fetched.status_code} | "
          f"JS-gerendert: {scraped.fetched.javascript_rendered}")
    print(f"Links: {len(links.images)} Bilder, {len(links.videos)} Videos, "
          f"{len(links.documents)} Dokumente, {len(links.others)} Andere")
    print(f"Datenbank: {settings.database_path}")
    return 0


def _run_domains(args: argparse.Namespace) -> int:
    database = ScraperDatabase(args.db)
    rows = database.domain_summary()
    database.close()
    if not rows:
        print("Keine Daten in der Datenbank.")
        return 0
    print(f"{'Domain':<35} {'Bilder':>7} {'Videos':>7} {'Doku':>6} {'Andere':>7}")
    for registrable, images, videos, documents, others in rows:
        print(f"{registrable:<35} {images:>7} {videos:>7} {documents:>6} {others:>7}")
    return 0


def _run_links(args: argparse.Namespace) -> int:
    database = ScraperDatabase(args.db)
    grouped = database.links_by_registrable_domain(args.domain)
    database.close()
    for category, rows in grouped.items():
        if not rows:
            continue
        print(f"\n== {category.upper()} ==")
        for url, source, context, page_url in rows:
            print(f"  {url}\n    Quelle: {page_url} ({source})")
    if all(not rows for rows in grouped.values()):
        print(f"Keine Links für Domain '{args.domain}' gefunden.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="webscraper",
        description="Lädt den Quellcode einer Seite herunter und speichert ihn "
                    "mit kategorisierten, absoluten Links in SQLite.",
    )
    common = _common_parser()
    parser.add_argument("--version", action="version",
                        version=f"webscraper {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    scrape_parser = subparsers.add_parser(
        "scrape", help="Seite herunterladen", parents=[common])
    scrape_parser.add_argument("url", nargs="?", default=None,
                               help="Ziel-URL; wenn weggelassen, per Eingabe abgefragt")
    scrape_parser.set_defaults(func=_run_scrape)

    domains_parser = subparsers.add_parser("domains", help="Domain-Übersicht der Datenbank",
                              parents=[common])
    domains_parser.set_defaults(func=_run_domains)

    links_parser = subparsers.add_parser("links", help="Links einer Registrable Domain anzeigen",
                              parents=[common])
    links_parser.add_argument("domain", help="z.B. spiegel.de")
    links_parser.set_defaults(func=_run_links)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)
    if not hasattr(args, "func"):
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
