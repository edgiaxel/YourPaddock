"""Rule-based processing is idempotent; grouping is conservative; a down model does not undo work."""

from datetime import UTC, datetime

from sqlalchemy import func, select

from app.ai.base import LLMUnavailableError
from app.db.enums import ExtractionStatus, SourceType
from app.db.models import ItemExtraction, Story, StoryItem
from app.db.repositories.source_items import upsert_observed_item
from app.schemas.sources import SourceItemUpsert
from app.services.item_processing import ItemProcessor
from tests.factories import make_source
from tests.support import FakeLLM, make_settings

T0 = datetime(2099, 3, 1, 12, 0, tzinfo=UTC)
LONG = "The team has confirmed a revised floor will run in Friday practice at the Testland Grand Prix."


async def seed(database, *, title: str, excerpt: str | None = LONG, url: str | None = None,
               content_hash: str | None = None, source_type: str = SourceType.EDITORIAL.value):
    async with database.session_scope() as session:
        source = await make_source(session, source_type=source_type)
        result = await upsert_observed_item(
            session,
            SourceItemUpsert(
                source_id=source.id,
                canonical_url=url or f"https://source.example.test/articles/{title[:20].replace(' ', '-')}",
                title=title,
                normalized_text=excerpt,
                content_hash=content_hash or title,
                observed_at=T0,
                published_at=T0,
            ),
        )
        return source.id, result.item.id


async def process(database, llm=None, **settings_kw) -> object:
    processor = ItemProcessor(database, make_settings(**settings_kw), llm)
    return await processor.process()


async def test_processing_is_idempotent(database):
    await seed(database, title="Ferrari brings new floor upgrade to Bahrain")
    first = await process(database)
    second = await process(database)
    assert first.processed == 1
    assert second.processed == 0
    async with database.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(ItemExtraction)) == 1
        assert await session.scalar(select(func.count()).select_from(Story)) == 1


async def test_near_duplicate_headlines_share_one_story(database):
    await seed(database, title="Ferrari brings new floor upgrade to Bahrain", url="https://a.example.test/1")
    await seed(database, title="Ferrari bring new floor upgrades to Bahrain", url="https://a.example.test/2")
    await process(database)
    async with database.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Story)) == 1
        assert await session.scalar(select(func.count()).select_from(StoryItem)) == 2


async def test_unrelated_items_do_not_share_a_story(database):
    await seed(database, title="Hamilton denies rumours of a Ferrari move", excerpt="The driver said the reports were not true.")
    await seed(
        database,
        title="Stewards issue decision on Turn 1 incident",
        excerpt="The stewards have published their decision.",
        url="https://a.example.test/other",
        content_hash="other",
    )
    await process(database)
    async with database.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Story)) == 2


async def test_model_unavailable_keeps_rule_results_and_stops(database):
    await seed(database, title="Ferrari brings new floor upgrade to Bahrain")
    llm = FakeLLM(LLMUnavailableError("Model server is not reachable."))
    report = await process(database, llm=llm)
    assert report.extracted == 0
    assert report.analysis_error is not None
    async with database.sessionmaker() as session:
        row = await session.scalar(select(ItemExtraction))
        assert row is not None
        assert row.status == ExtractionStatus.PENDING.value
        assert row.label  # rules already ran
        assert await session.scalar(select(func.count()).select_from(Story)) == 1


async def test_successful_extraction_stores_grounded_claims_only(database):
    _, item_id = await seed(
        database,
        title="Team confirms new floor",
        excerpt="The team has confirmed a revised floor will run in practice.",
        source_type=SourceType.OFFICIAL.value,
    )
    llm = FakeLLM(
        {
            "category": "technical",
            "reporting": "reported_fact",
            "summary": "The team confirmed a revised floor will run in practice.",
            "entities": [{"type": "team", "name": "The team"}, {"type": "driver", "name": "Max Verstappen"}],
            "claims": [
                {
                    "text": "A revised floor will run in practice.",
                    "claim_type": "fact",
                    "evidence_excerpt": "a revised floor will run in practice",
                },
                {
                    "text": "The car is half a second faster.",
                    "claim_type": "fact",
                    "evidence_excerpt": "half a second faster than last year",
                },
            ],
            "importance": 3,
            "uncertainties": [],
        }
    )
    report = await process(database, llm=llm)
    assert report.extracted == 1
    async with database.sessionmaker() as session:
        row = await session.scalar(select(ItemExtraction).where(ItemExtraction.source_item_id == item_id))
        assert row.status == ExtractionStatus.COMPLETED.value
        assert row.validation["dropped_claims"] == 1
        assert row.validation["dropped_entities"] == 1
        from app.db.models import Claim

        claims = (await session.scalars(select(Claim))).all()
        assert len(claims) == 1
        assert "half a second" not in claims[0].claim_text
