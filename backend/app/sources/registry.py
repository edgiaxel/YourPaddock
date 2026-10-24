"""The source registry: which sources exist, their recorded terms, and how to build their adapters."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from app.core.config import Settings
from app.db.enums import AccessMethod, SourceType
from app.schemas.sources import SourceUpsert
from app.sources import f1_news, jolpica
from app.sources.base import SourceAdapter
from app.sources.http import BoundHttp, RequestPolicy

# Date the terms/robots below were last read by a human. Re-verify before relying on a source.
TERMS_REVIEWED_AT = datetime(2026, 10, 24, tzinfo=UTC)


@dataclass(frozen=True)
class SourceSpec:
    registry: SourceUpsert
    request_policy: RequestPolicy
    build: Callable[[BoundHttp], SourceAdapter]

    @property
    def slug(self) -> str:
        return self.registry.slug


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def default_specs(settings: Settings) -> list[SourceSpec]:
    return [
        SourceSpec(
            registry=SourceUpsert(
                slug=f1_news.SLUG,
                name="Formula 1 - Latest news (RSS)",
                base_url="https://www.formula1.com/",
                source_type=SourceType.OFFICIAL,
                access_method=AccessMethod.RSS,
                terms_url="https://www.formula1.com/en/information/legal-notices.7egvZU48hzrypubGBNcQKt",
                terms_reviewed_at=TERMS_REVIEWED_AT,
                attribution_text=(
                    "Source: Formula1.com. Titles and descriptions are shown unmodified and link to the "
                    "original page. Non-commercial use only (F1 RSS Terms of Use)."
                ),
                owner="Formula 1 (Formula1.com)",
                rate_limit_seconds=1,
            ),
            request_policy=RequestPolicy(
                allowed_hosts=frozenset({_host(settings.f1_news_feed_url)}),
                min_interval_seconds=1.0,
                max_requests=6,
            ),
            build=lambda http: f1_news.F1NewsRssAdapter(http, feed_url=settings.f1_news_feed_url),
        ),
        SourceSpec(
            registry=SourceUpsert(
                slug=jolpica.SLUG,
                name="Jolpica-F1 (calendar, results, standings)",
                base_url="https://api.jolpi.ca/ergast/f1/",
                source_type=SourceType.API,
                access_method=AccessMethod.API,
                terms_url="https://github.com/jolpica/jolpica-f1/blob/main/TERMS.md",
                terms_reviewed_at=TERMS_REVIEWED_AT,
                attribution_text=(
                    "Data: Jolpica-F1 (https://github.com/jolpica/jolpica-f1), licensed CC BY-NC-SA 4.0. "
                    "Non-commercial use only."
                ),
                owner="Jolpica-F1 maintainers (volunteer-run)",
                # Their documented limits are 4 req/s burst and 500 req/hour; we stay far below.
                rate_limit_seconds=1,
            ),
            request_policy=RequestPolicy(
                allowed_hosts=frozenset({_host(settings.jolpica_base_url)}),
                min_interval_seconds=1.0,
                max_requests=20,
            ),
            build=lambda http: jolpica.JolpicaAdapter(
                http, base_url=settings.jolpica_base_url, season=settings.jolpica_season
            ),
        ),
    ]
