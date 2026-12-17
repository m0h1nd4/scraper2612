"""URL helpers: absolute resolution, domain extraction and link categorisation."""

from urllib.parse import urljoin, urlsplit

from .models import Link

MULTI_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "co.jp", "co.nz", "com.au",
    "net.au", "org.au", "com.br", "com.mx", "co.za", "com.sg", "co.in",
}

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".ico",
    ".tif", ".tiff", ".avif",
}
VIDEO_EXTENSIONS = {
    ".mp4", ".webm", ".avi", ".mkv", ".mov", ".flv", ".wmv", ".m4v",
    ".mpg", ".mpeg", ".ogv", ".3gp",
}
DOCUMENT_EXTENSIONS = {
    ".pdf", ".txt", ".doc", ".docx", ".rtf", ".odt", ".xls", ".xlsx",
    ".csv", ".ppt", ".pptx", ".md", ".epub",
}
OTHER_SCHEMES = {"mailto:", "tel:", "javascript:", "data:", "#"}


def absolute_url(base_url: str, link: str) -> str | None:
    """Resolve *link* against *base_url* into a cleaned absolute URL."""
    link = (link or "").strip()
    if not link or link.startswith(tuple(OTHER_SCHEMES)):
        return None
    try:
        absolute = urljoin(base_url, link)
        parts = urlsplit(absolute)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return absolute


def registrable_domain(host: str) -> str:
    """Return the registrable domain (e.g. 'spiegel.de') for a host."""
    host = host.lower().rstrip(".")
    if host.isdigit():
        return host
    labels = host.split(".")
    if len(labels) <= 2:
        return host
    if ".".join(labels[-2:]) in MULTI_PART_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def domain_of(url: str) -> tuple[str, str]:
    """Return (domain, registrable_domain) for an absolute URL."""
    host = urlsplit(url).netloc.lower()
    if "@" in host:
        host = host.split("@", 1)[1]
    host = host.split(":")[0]
    return host, registrable_domain(host)


def categorise(url: str) -> str:
    """Return the category bucket for an absolute URL."""
    path = urlsplit(url).path.lower()
    if path.endswith(tuple(IMAGE_EXTENSIONS)):
        return "images"
    if path.endswith(tuple(VIDEO_EXTENSIONS)):
        return "videos"
    if path.endswith(tuple(DOCUMENT_EXTENSIONS)):
        return "documents"
    return "others"


def make_link(base_url: str, raw: str, source: str, context: str = "") -> Link | None:
    """Build a Link model from a raw URL fragment, or None if unusable."""
    absolute = absolute_url(base_url, raw)
    if absolute is None:
        return None
    domain, registrable = domain_of(absolute)
    return Link(
        url=absolute,
        domain=domain,
        registrable_domain=registrable,
        source=source,
        context=context.strip(),
    )
