"""Mobile-friendly entry point (e.g. Pydroid): no CLI arguments needed.

Usage: run this file directly, then enter a URL when prompted.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from webscraper.cli import _normalise_input_url, _prompt_for_url
from webscraper.config import Settings
from webscraper.scraper import Scraper


def main() -> int:
    url = _normalise_input_url(_prompt_for_url())
    print(f"Lade {url} ...")
    scraper = Scraper(Settings(database_path="scraper.db"))
    try:
        scraped = scraper.scrape(url)
    except Exception as error:
        print(f"Fehler: {error}")
        return 1
    finally:
        scraper.close()
    links = scraped.links
    print("\nFertig!")
    print(f"Seite gespeichert: {scraped.fetched.url}")
    print(f"Status: {scraped.fetched.status_code}")
    print(f"Links: {len(links.images)} Bilder, {len(links.videos)} Videos, "
          f"{len(links.documents)} Dokumente, {len(links.others)} Andere")
    print("Datenbank: scraper.db")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
