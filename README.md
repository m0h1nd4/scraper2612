# webscraper

Ein professionell strukturiertes Python-CLI-Tool, das den vollständigen Quellcode
einer Webseite herunterlädt, in einer SQLite-Datenbank speichert und alle im Code
enthaltenen Links extrahiert, kategorisiert und nach Herkunfts-Domain gruppiert.

## Features

- **CLI-Tool** – URL als Argument oder interaktiv per Eingabeaufforderung
- **Fake User Agent** – jede Anfrage erhält einen zufälligen, realistischen
  Browser-User-Agent (`fake-useragent`)
- **JavaScript-Seiten** – optional rendert der Scraper die Seite in einem echten
  Chromium-Browser (Playwright), sodass erst zur Laufzeit per JS erzeugte Links
  im Quelltext landen
- **Keine Folge-Downloads** – es wird genau eine Seite geladen, Links werden nur
  extrahiert, nie heruntergeladen
- **Absolute Links** – alle relativen Links werden zur zugehörigen absoluten URL
  aufgelöst und so gespeichert
- **Kategorisierung** – Bilder, Videos, Dokumente/Texte und sonstige Links
  landen jeweils in einer eigenen Tabelle
- **Domain-Gruppierung** – jede Domain wird normalisiert (z. B.
  `www.spiegel.de` → `spiegel.de`), sodass man alle Links einer Domain
  abfragen kann
- **Nachvollziehbarkeit** – jeder Link ist per Fremdschlüssel mit der Seite
  verknüpft, von der er stammt

## Installation

```bash
pip install -e .
```

Für JavaScript-Rendering zusätzlich:

```bash
pip install -e ".[js]"
playwright install chromium
```

## Verwendung

### Seite scrapen

```bash
# URL direkt mitgeben
webscraper scrape https://www.spiegel.de

# alternativ: ohne URL, dann wird sie interaktiv abgefragt
webscraper scrape

# JavaScript-Seite rendern
webscraper scrape https://example.com --render-js
```

Optionen (vor oder nach dem Subkommando):

| Option | Beschreibung |
|---|---|
| `--db PATH` | Pfad zur SQLite-Datenbank (Standard: `scraper.db`) |
| `--render-js` | Seite in Chromium rendern (JS-Inhalt erwischen) |
| `--timeout N` | HTTP-Timeout in Sekunden (Standard: 30) |
| `--insecure` | TLS-Zertifikatsprüfung deaktivieren |
| `-v` | Ausführliche Logausgabe |

### Domain-Übersicht anzeigen

```bash
webscraper domains
```

Zeigt pro Registrable Domain (z. B. `spiegel.de`), wie viele Bilder, Videos,
Dokumente und sonstige Links gespeichert sind.

### Alle Links einer Domain anzeigen

```bash
webscraper links spiegel.de
```

Listet jeden Link mit der Seite, von der er stammt, und der Fundstelle
(HTML-Element/Attribut).

## Datenbankschema

```
domains                 pages                    images / videos /
┌────────────────┐      ┌───────────────────┐   documents / other_links
│ id             │◄─────┤│ domain_id         │◄──┌─────────────────┐
│ domain         │      │ id                │──►│ page_id         │
│ registrable_   │◄─────│                   │   │ domain_id  ─────│──► domains
│   domain       │◄─────│ domain_id         │   │ url             │
└────────────────┘      │ url, fetched_at, │   │ source          │
                        │ status_code,     │   │ context         │
                        │ content_hash,    │   └─────────────────┘
                        │ user_agent,      │
                        │ js_rendered,     │
                        │ raw_html         │
                        └───────────────────┘
```

- **`pages`** – eine Zeile pro gescrapter Seite inkl. des kompletten
  Roh-Quellcodes (`raw_html`), Statuscode, Zeitstempel, User-Agent und
  Content-Hash. Erneutes Scrapen derselben URL aktualisiert die Zeile.
- **`domains`** – normalisierte Hosts mit Registrable Domain
  (`media.example.co.uk` → `example.co.uk`).
- **`images`, `videos`, `documents`, `other_links`** – kategorisierte Links,
  jeweils mit `page_id` (woher der Link kommt) und `domain_id` (wohin er zeigt),
  `source` (HTML-Selektor, z. B. `img[alt]`, `a[href]`, `html-comment`) und
  optionalen Kontext (Alt-Text bzw. Linktext). `UNIQUE (page_id, url)`
  verhindert Duplikate.

Kategorie-Zuordnung über Dateiendung bzw. HTML-Element:

| Tabelle | Inhalt |
|---|---|
| `images` | `img src`/`data-src`, `video poster`, `source src`, … und URLs auf `.jpg`, `.png`, `.webp`, … |
| `videos` | `video src`, `iframe src`, `embed src` und `.mp4`, `.webm`, … |
| `documents` | `.pdf`, `.txt`, `.docx`, `.csv`, … |
| `other_links` | alle übrigen HTTP(S)-Links |

Nicht-HTTP-Ziele wie `mailto:`, `tel:`, `javascript:` und Sprungmarken werden
gefiltert.

## Projektstruktur

```
webscraper/
├── __init__.py      Version
├── __main__.py      python -m webscraper
├── cli.py           argparse-CLI (scrape, domains, links)
├── config.py        Settings (Dataclass)
├── models.py        Domain-Modelle (FetchedPage, Link, ExtractedLinks, …)
├── urls.py          URL-Normalisierung, Domain-Extraktion, Kategorisierung
├── fetcher.py       Download mit Fake-User-Agent, optional Playwright-Rendering
├── extractor.py    HTML-Parsing und Link-Extraktion (inkl. Kommentare)
├── scraper.py       Pipeline: fetch → extract → store
└── storage.py       SQLite-Schema und Persistenz
```

## Architektur

Das Tool folgt einer klassischen Schichtung:

1. **Fetcher** (Download) – `requests` mit zufälligem Fake-User-Agent; bei
   `--render-js` wird stattdessen ein headless Chromium via Playwright
   betrieben und der gerenderte DOM-Quelltext übernommen.
2. **LinkExtractor** (Parsing) – BeautifulSoup parst den Roh-HTML, entfernt
   `script`/`style`, extrahiert Links aus Medien-Tags, Ankern und HTML-Kommentaren
   (relevant für JS-Seiten, die URLs in Kommentaren verstecken), löst alles zu
   absoluten URLs auf und dedupliziert.
3. **ScraperDatabase** (Persistenz) – normalisiertes SQLite-Schema mit
   Fremdschlüsseln, Indizes und `ON DELETE CASCADE`; stellt Abfragen pro
   Registrable Domain bereit.
4. **Scraper** (Pipeline) – verdrahtet die Schichten; die CLI ist dünn gehalten.

## Programmatische Nutzung

```python
from webscraper.config import Settings
from webscraper.scraper import Scraper
from webscraper.storage import ScraperDatabase

scraper = Scraper(Settings(database_path="scraper.db", render_javascript=True))
scraper.scrape("https://example.com")
scraper.close()

db = ScraperDatabase("scraper.db")
print(db.domain_summary())
print(db.links_by_registrable_domain("example.com"))
db.close()
```

## Rechtliches

Nur für Seiten nutzen, deren Nutzungsschranken das Scrapen erlauben. Der
Scraper respektiert robots.txt nicht automatisch – bei produktivem Einsatz
entsprechend ergänzen.
