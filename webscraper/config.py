"""Runtime configuration for the scraper."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings."""

    database_path: str = "scraper.db"
    request_timeout: int = 30
    render_javascript: bool = False
    render_timeout_ms: int = 15_000
    verify_tls: bool = True
    extra_headers: dict[str, str] = field(default_factory=dict)
