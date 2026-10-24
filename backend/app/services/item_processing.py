"""Turns stored news items into labelled, entity-linked, grouped developments.

Runs after ingestion in every refresh (and from ``python -m app.jobs.process``):

1. Rules (fast, no model): for each item whose CURRENT content has no processing row, decide the
   reporting label and category, link entities found in the text, and group it into a story.
2. Model (bounded): for rows still waiting, ask the configured provider for a structured
   extraction, validate/ground it, store claims, and refine label/category/importance.

Unchanged content is never processed twice (one row per item + content hash). Each item is
written in its own transaction so one bad item cannot undo the others. If the model server is
unreachable the step stops early and the rows stay pending for the next run.
"""

import logging
import re
import time
import unicodedata
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import LLMError, LLMProvider, LLMUnavailableError
from app.ai.extraction import PROMPT_VERSION, GroundedExtraction, extract_item
from app.core.config import Settings
from app.db.enums import (
    ClaimType,
    EntityMethod,
    EntityType,
    ExtractionStatus,
    ReportLabel,
    StoryCategory,
    StoryStatus,
)
from app.db.models import ItemExtraction, SourceItem, Source, Story
from app.db.repositories import analysis as repo
from app.db.repositories import claims as claims_repo
from app.db.session import Database
from app.schemas.stories import ClaimCreate
from app.services.classification import classify_label, item_importance, rule_category
from app.services.entities import EntityMatcher, EntityRef
from app.services.story_grouping import GROUPING_WINDOW, ItemFeatures, StoryCandidate, choose_story

logger = logging.getLogger(__name__)

_SLUG = re.compile(r"[^a-z0-9]+")


@dataclass
class ProcessingReport:
    processed: int = 0
    extracted: int = 0
    extraction_failures: int = 0
    extraction_pending: int = 0
    analysis_error: str | None = None


ProgressCallback = Callable[[ProcessingReport], Awaitable[None]]


def story_slug(title: str, item_id: UUID) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    base = _SLUG.sub("-", ascii_title.lower()).strip("-")[:80].rstrip("-") or "story"
    return f"{base}-{item_id.hex[:8]}"


class ItemProcessor:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        llm: LLMProvider | None,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._db = database
        self._settings = settings
        self._llm = llm
        self._clock = clock
        self._monotonic = monotonic

    @property
    def llm(self) -> LLMProvider | None:
        return self._llm

    async def process(
        self, *, progress: ProgressCallback | None = None, extraction_limit: int | None = None
    ) -> ProcessingReport:
        report = ProcessingReport()
        matcher = await self._load_matcher()
        await self._apply_rules(matcher, report, progress)
        limit = self._settings.extraction_max_items_per_run if extraction_limit is None else extraction_limit
        if self._llm is not None and limit > 0:
            await self._extract(matcher, report, progress, limit)
        if self._llm is not None:
            async with self._db.session_scope() as session:
                report.extraction_pending = await repo.count_extractions_waiting(
                    session, max_attempts=self._settings.extraction_max_attempts
                )
        if progress:
            await progress(report)
        return report

    async def _load_matcher(self) -> EntityMatcher:
        async with self._db.session_scope() as session:
            drivers, constructors, races = await repo.load_matcher_records(session)
        return EntityMatcher(drivers, constructors, races)

    # --- 1. rules ---------------------------------------------------------------------------

    async def _apply_rules(
        self, matcher: EntityMatcher, report: ProcessingReport, progress: ProgressCallback | None
    ) -> None:
        async with self._db.session_scope() as session:
            pending = await repo.items_needing_processing(
                session, limit=self._settings.processing_max_items_per_run
            )
        for entry in pending:
            try:
                async with self._db.session_scope() as session:
                    await self._process_item(session, entry, matcher)
            except Exception as exc:  # noqa: BLE001 - one bad item must not stop the others
                logger.exception("Processing item %s failed: %s", entry.item.id, type(exc).__name__)
                continue
            report.processed += 1
            if progress and report.processed % 10 == 0:
                await progress(report)

    async def _process_item(self, session: AsyncSession, entry: repo.PendingItem, matcher: EntityMatcher) -> None:
        item, source, version = entry.item, entry.source, entry.version
        refs = matcher.match(f"{item.title}\n{item.normalized_text or ''}", season=_season(item))
        decision = classify_label(source_type=source.source_type, title=item.title, excerpt=item.normalized_text)
        category = rule_category(
            item.title, item.normalized_text,
            has_team_or_driver=any(r.type in (EntityType.DRIVER, EntityType.CONSTRUCTOR) for r in refs),
        )
        row = await repo.insert_extraction(session, {
            "source_item_id": item.id,
            "source_item_version_id": version.id,
            "content_hash": item.content_hash,
            "status": (ExtractionStatus.PENDING if self._llm else ExtractionStatus.SKIPPED).value,
            "label": decision.label.value,
            "label_basis": decision.basis,
            "category": category.value,
            "importance": item_importance(decision.label, category, None),
        })
        if row is None:  # processed concurrently
            return
        await repo.replace_entities(session, item.id, refs, EntityMethod.RULE)
        await repo.replace_entities(session, item.id, [], EntityMethod.MODEL)  # stale after a content change
        await self._group(session, item, category, refs)

    async def _group(self, session: AsyncSession, item: SourceItem, category: StoryCategory,
                     refs: list[EntityRef]) -> None:
        existing = await repo.story_id_for_item(session, item.id)
        if existing is not None:  # grouping is sticky; an edited item stays in its story
            await self.refresh_story(session, existing)
            return

        event_at = item.published_at or item.first_seen_at
        rows = await repo.candidate_story_items(
            session, earliest=event_at - GROUPING_WINDOW, latest=event_at + GROUPING_WINDOW
        )
        entity_map = await repo.entity_keys_for_items(session, [r.item_id for r in rows])
        by_story: dict[UUID, list[ItemFeatures]] = defaultdict(list)
        for r in rows:
            by_story[r.story_id].append(ItemFeatures.build(
                item_id=str(r.item_id), title=r.title, excerpt=r.excerpt, category=r.category,
                entities=entity_map.get(r.item_id, frozenset()), event_at=r.event_at,
            ))
        me = ItemFeatures.build(
            item_id=str(item.id), title=item.title, excerpt=item.normalized_text, category=category.value,
            entities=frozenset((r.type.value, r.key) for r in refs), event_at=event_at,
        )
        decision = choose_story(me, [StoryCandidate(str(sid), tuple(feats)) for sid, feats in by_story.items()])

        if decision is not None:
            story_id = UUID(decision.story_id)
            await repo.link_item(session, story_id=story_id, source_item_id=item.id,
                                 reason=decision.reason, score=decision.score)
        else:
            story = Story(
                slug=story_slug(item.title, item.id), title=item.title, category=category.value,
                status=StoryStatus.DEVELOPING.value, importance=3,
                first_published_at=item.published_at, last_updated_at=event_at,
            )
            session.add(story)
            await session.flush()
            story_id = story.id
            await repo.link_item(session, story_id=story_id, source_item_id=item.id, reason=None, score=None)
        await self.refresh_story(session, story_id)

    async def refresh_story(self, session: AsyncSession, story_id: UUID) -> None:
        """Recompute a story's derived fields from its items (title, dates, category, status...)."""
        members = await repo.story_members(session, story_id)
        story = await session.get(Story, story_id)
        if story is None or not members:
            return
        lead = members[0]
        lead_ex = lead.extraction
        extractions = [m.extraction for m in members if m.extraction is not None]

        story.title = lead.title
        published = [m.published_at for m in members if m.published_at is not None]
        story.first_published_at = min(published) if published else None
        story.last_updated_at = max(
            max(m.published_at or m.first_seen_at, m.last_changed_at or m.first_seen_at) for m in members
        )
        if lead_ex is not None:
            story.category = lead_ex.category
        distinct_sources = len({m.source_id for m in members})
        top = max((e.importance for e in extractions), default=story.importance)
        story.importance = max(1, min(5, top + (1 if distinct_sources >= 2 else 0)))
        labels = {e.label for e in extractions}
        story.status = (
            StoryStatus.CONFIRMED.value
            if labels & {ReportLabel.OFFICIAL.value, ReportLabel.CONFIRMED.value}
            else StoryStatus.DEVELOPING.value
        )
        if lead_ex is not None and lead_ex.status == ExtractionStatus.COMPLETED.value and lead_ex.summary:
            story.summary = lead_ex.summary
            story.summary_model_provider = lead_ex.model_provider
            story.summary_model_name = lead_ex.model_name
            story.summary_prompt_version = lead_ex.prompt_version
            story.summarized_at = lead_ex.extracted_at
        else:
            story.summary = story.summary_model_provider = story.summary_model_name = None
            story.summary_prompt_version = None
            story.summarized_at = None
        await session.flush()

    # --- 2. model ---------------------------------------------------------------------------

    async def _extract(
        self, matcher: EntityMatcher, report: ProcessingReport, progress: ProgressCallback | None, limit: int
    ) -> None:
        llm = self._llm
        assert llm is not None
        deadline = self._monotonic() + self._settings.extraction_time_budget_seconds
        async with self._db.session_scope() as session:
            rows = await repo.extractions_for_model(
                session, max_attempts=self._settings.extraction_max_attempts, limit=limit
            )
        for extraction, item, source in rows:
            if self._monotonic() >= deadline:
                break
            try:
                result = await extract_item(
                    llm, publisher=source.name, source_type=source.source_type,
                    title=item.title, excerpt=item.normalized_text,
                )
            except LLMUnavailableError as exc:
                report.analysis_error = exc.message
                logger.warning("Model extraction stopped: %s", exc.message)
                break
            except LLMError as exc:
                await self._mark_failed(extraction.id, exc.message)
                report.extraction_failures += 1
            except Exception as exc:  # noqa: BLE001
                logger.exception("Extraction of item %s crashed: %s", item.id, type(exc).__name__)
                await self._mark_failed(extraction.id, "Unexpected error during extraction.")
                report.extraction_failures += 1
            else:
                async with self._db.session_scope() as session:
                    await self._store_extraction(session, extraction.id, item, source, result, matcher)
                report.extracted += 1
            if progress:
                await progress(report)

    async def _mark_failed(self, extraction_id: UUID, message: str) -> None:
        async with self._db.session_scope() as session:
            row = await session.get(ItemExtraction, extraction_id, with_for_update=True)
            if row is None:
                return
            row.status = ExtractionStatus.FAILED.value
            row.attempts += 1
            row.error = message[:300]
            row.model_provider = self._llm.provider if self._llm else None
            row.model_name = self._llm.model if self._llm else None
            row.prompt_version = PROMPT_VERSION

    async def _store_extraction(
        self, session: AsyncSession, extraction_id: UUID, item: SourceItem, source: Source,
        result: GroundedExtraction, matcher: EntityMatcher,
    ) -> None:
        llm = self._llm
        assert llm is not None
        row = await session.get(ItemExtraction, extraction_id, with_for_update=True)
        if row is None:
            return
        out = result.output
        decision = classify_label(
            source_type=source.source_type, title=item.title, excerpt=item.normalized_text,
            model_reporting=out.reporting,
        )
        row.status = ExtractionStatus.COMPLETED.value
        row.attempts += 1
        row.label = decision.label.value
        row.label_basis = decision.basis
        row.category = out.category.value
        row.category_from_model = True
        row.importance = item_importance(decision.label, out.category, out.importance)
        row.summary = out.summary
        row.model_reporting = out.reporting
        row.model_importance = out.importance
        row.uncertainties = out.uncertainties
        row.model_provider = llm.provider
        row.model_name = llm.model
        row.prompt_version = PROMPT_VERSION
        row.latency_ms = result.response.latency_ms
        row.extracted_at = self._clock()
        row.error = None
        row.validation = {
            "model_attempts": result.attempts,
            "dropped_claims": result.dropped_claims,
            "dropped_entities": result.dropped_entities,
            "dropped_stated": result.dropped_stated,
        }
        await session.flush()

        story_id = await repo.story_id_for_item(session, item.id)
        stated_claims = [
            ClaimCreate(
                source_item_id=item.id, source_item_version_id=row.source_item_version_id, story_id=story_id,
                claim_text=s.text if not s.when_text else f"{s.text} — {s.when_text}",
                claim_type=ClaimType.FACT,
                evidence_excerpt=s.evidence_excerpt,
                model_provider=llm.provider, model_name=llm.model, prompt_version=PROMPT_VERSION,
            )
            for s in result.stated_items
        ]
        await claims_repo.add_claims(session, [
            ClaimCreate(
                source_item_id=item.id, source_item_version_id=row.source_item_version_id, story_id=story_id,
                claim_text=c.text, claim_type=c.claim_type, evidence_excerpt=c.evidence_excerpt,
                model_provider=llm.provider, model_name=llm.model, prompt_version=PROMPT_VERSION,
            )
            for c in result.claims
        ] + stated_claims)
        season = _season(item)
        model_refs = [ref for e in result.entities if (ref := matcher.resolve(e.type, e.name, season=season))]
        await repo.replace_entities(session, item.id, model_refs, EntityMethod.MODEL)
        if story_id is not None:
            await self.refresh_story(session, story_id)


def _season(item: SourceItem) -> int:
    return (item.published_at or item.first_seen_at).year
