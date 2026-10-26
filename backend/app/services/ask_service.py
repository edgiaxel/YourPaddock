"""Ask Paddock: retrieve stored evidence, then ask the configured model to cite it.

Retrieval and ranking are ordinary code. The model never chooses which tools to call.
A fresh check runs only when the caller sets ``request_fresh`` and only through the
registered news adapter. Provider failures stay on the investigation; they never
switch to another provider.
"""

import logging
import re
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.answering import (
    MAX_EVIDENCE,
    PROMPT_VERSION,
    EvidenceSnippet,
    ValidatedAnswer,
    answer_question,
    render_answer,
    search_terms,
    validate_answer,
)
from app.ai.base import LLMError, LLMProvider, LLMUnavailableError
from app.core.config import Settings
from app.core.errors import AppError
from app.core.text import fold
from app.db.enums import InvestigationStatus, RefreshTrigger
from app.db.models import Investigation, Story
from app.db.repositories import investigations as inv_repo
from app.db.repositories import news as news_repo
from app.db.repositories.analysis import load_matcher_records
from app.db.repositories.news import NewsRow
from app.db.session import Database
from app.schemas.ask import DiscoveryHitOut, EvidenceOut, InvestigationRead, StatementOut
from app.services.entities import EntityMatcher
from app.services.research import ResearchTrace, needs_live_research, run_research
from app.services.refresh_service import RefreshAlreadyRunningError, RefreshService, RefreshTooSoonError
from app.sources.editorial_rss import FEEDS as EDITORIAL_FEEDS
from app.sources.f1_news import SLUG as NEWS_SLUG

logger = logging.getLogger(__name__)

_YEAR = re.compile(r"\b(20\d{2})\b")


class AskService:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        llm: LLMProvider | None,
        refresh: RefreshService | None = None,
    ) -> None:
        self._db = database
        self._settings = settings
        self._llm = llm
        self._refresh = refresh

    async def ask(
        self,
        *,
        question: str,
        story_id: UUID | None = None,
        prior_investigation_id: UUID | None = None,
        request_fresh: bool = False,
        discover: bool = False,
    ) -> InvestigationRead:
        question = " ".join(question.split())
        fresh_note = await self._fresh(request_fresh)
        async with self._db.session_scope() as session:
            if story_id is not None and await session.get(Story, story_id) is None:
                raise AppError(404, "story_not_found", "Story not found.")
            prior: Investigation | None = None
            if prior_investigation_id is not None:
                prior = await inv_repo.get_investigation(session, prior_investigation_id)
                if prior is None:
                    raise AppError(404, "investigation_not_found", "Investigation not found.")
            resolved_story = story_id or (prior.story_id if prior else None)
            investigation = await inv_repo.add_investigation(
                session,
                question=question,
                story_id=resolved_story,
                parent_id=prior.id if prior else None,
            )
            investigation_id = investigation.id
            prior_question = prior.question if prior and prior.answer_markdown else None
            prior_answer = prior.answer_markdown if prior else None
            prior_ids = await inv_repo.evidence_item_ids(session, prior.id) if prior else []
            drivers, constructors, races = await load_matcher_records(session)
            years = [int(year) for year in _YEAR.findall(question)]
            folded, tokens, phrases = search_terms(question)
            refs = EntityMatcher(drivers, constructors, races).match(
                folded, season=years[-1] if years else None,
            )
            pairs = [(ref.type.value, ref.key) for ref in refs]
            candidate_ids = await inv_repo.search_item_ids(
                session,
                tokens=tokens,
                phrases=phrases,
                entity_pairs=pairs,
                story_id=resolved_story,
                prior_ids=prior_ids,
            )
            rows = await news_repo.load_news_rows(session, candidate_ids)
            entities = await inv_repo.entity_pairs_for_items(session, [row.item.id for row in rows])
            ranked = _rank(
                rows,
                tokens=tokens,
                phrases=phrases,
                pairs=set(pairs),
                story_id=resolved_story,
                prior_ids=set(prior_ids),
                entities=entities,
            )[:MAX_EVIDENCE]
            claims = await news_repo.claims_for_items(session, [row.item.id for row in ranked])
            stories = await inv_repo.story_ids_for_items(session, [row.item.id for row in ranked])

        snippets = _snippets(ranked, claims, stories)
        if needs_live_research(question=question, stored_count=len(snippets), discover=discover):
            async with self._db.session_scope() as session:
                research = await run_research(
                    session,
                    self._settings,
                    question=question,
                    phrases=phrases,
                    tokens=tokens,
                    stored_count=len(snippets),
                    discover=discover,
                )
            if research.evidence_ids:
                extra_ids = [UUID(item_id) for item_id in research.evidence_ids]
                async with self._db.session_scope() as session:
                    extra_rows = await news_repo.load_news_rows(session, extra_ids)
                    extra_claims = await news_repo.claims_for_items(session, extra_ids)
                    extra_stories = await inv_repo.story_ids_for_items(session, extra_ids)
                known = {row.item.id for row in ranked}
                merged = ranked + [row for row in extra_rows if row.item.id not in known]
                claims = {**claims, **extra_claims}
                stories = {**stories, **extra_stories}
                snippets = _snippets(merged[:MAX_EVIDENCE], claims, stories)
        else:
            research = ResearchTrace(
                status="stored_only",
                note="Stored articles were enough. No live search ran.",
            )
        validated: ValidatedAnswer | None = None
        error: str | None = None
        latency: int | None = None
        status = InvestigationStatus.COMPLETED
        attempted = bool(snippets and self._llm)
        research_note = research.note if research else None
        answer_note = " ".join(part for part in (fresh_note, research_note) if part) or None
        if not snippets:
            validated = ValidatedAnswer(unresolved=["No stored articles matched this question."])
            answer = render_answer(validated, extra_note=answer_note)
            payload = _payload(validated, None)
        elif self._llm is None:
            status = InvestigationStatus.FAILED
            error = "Model answering is disabled (LLM_PROVIDER=none)."
            answer = None
            payload = _payload(ValidatedAnswer(), None)
        else:
            try:
                output, response = await answer_question(
                    self._llm,
                    question=question,
                    evidence=snippets,
                    prior_question=prior_question,
                    prior_answer=prior_answer,
                )
                validated = validate_answer(output, snippets)
                latency = response.latency_ms
                answer = render_answer(validated, extra_note=answer_note)
                payload = _payload(validated, latency)
            except LLMUnavailableError as exc:
                status = InvestigationStatus.FAILED
                error = exc.message
                answer = None
                payload = _payload(ValidatedAnswer(), None)
            except LLMError as exc:
                status = InvestigationStatus.FAILED
                error = exc.message
                answer = None
                payload = _payload(ValidatedAnswer(), None)

        payload["research"] = research.as_dict()
        payload["discovery"] = [
            {
                "title": item["title"],
                "url": item["url"],
                "snippet": None,
                "provider": research.provider or "search",
                "verified": False,
            }
            for item in research.discovered
            if not item.get("accepted")
        ]
        payload["discovery_error"] = research.note if research.status in {"failed", "partial_failure", "unavailable"} else None
        used = validated.used_labels if validated else set()
        async with self._db.session_scope() as session:
            row = await inv_repo.get_investigation(session, investigation_id)
            assert row is not None
            inv_repo.stamp(
                row,
                status=status.value,
                answer=answer,
                payload=payload,
                provider=self._llm.provider if attempted else None,
                model=self._llm.model if attempted else None,
                prompt_version=PROMPT_VERSION if status == InvestigationStatus.COMPLETED and attempted else None,
                error=error,
                finished_at=datetime.now(UTC),
            )
            await inv_repo.replace_evidence(
                session,
                investigation_id,
                [
                    {
                        "citation_label": snippet.label,
                        "source_item_id": UUID(snippet.source_item_id),
                        "claim_id": None,
                        "relevance_score": Decimal(f"{max(0, 1 - index * 0.1):.4f}"),
                        "used_in_answer": snippet.label in used,
                    }
                    for index, snippet in enumerate(snippets)
                ],
            )
        logger.info(
            "investigation %s status %s provider %s latency_ms %s",
            investigation_id,
            status.value,
            self._llm.provider if self._llm else None,
            latency,
        )
        async with self._db.sessionmaker() as session:
            return await self.present(session, investigation_id)

    async def present(self, session: AsyncSession, investigation_id: UUID) -> InvestigationRead:
        row = await inv_repo.get_investigation(session, investigation_id)
        if row is None:
            raise AppError(404, "investigation_not_found", "Investigation not found.")
        stored = await inv_repo.list_evidence(session, investigation_id)
        item_ids = [item.source_item_id for item in stored]
        news = {item.item.id: item for item in await news_repo.load_news_rows(session, item_ids)}
        claims = await news_repo.claims_for_items(session, item_ids)
        stories = await inv_repo.story_ids_for_items(session, item_ids)
        payload = row.answer_payload or {}
        return InvestigationRead(
            id=row.id,
            question=row.question,
            status=row.status,
            answer=row.answer_markdown,
            facts=[StatementOut.model_validate(item) for item in payload.get("facts", [])],
            inferences=[StatementOut.model_validate(item) for item in payload.get("inferences", [])],
            unresolved=list(payload.get("unresolved") or []),
            evidence=[
                _evidence_out(link, news.get(link.source_item_id), claims.get(link.source_item_id, []), stories)
                for link in stored
                if link.source_item_id in news
            ],
            discovery=[DiscoveryHitOut.model_validate(item) for item in payload.get("discovery") or []],
            discovery_error=payload.get("discovery_error"),
            research_status=(payload.get("research") or {}).get("research_status"),
            story_id=row.story_id,
            parent_id=row.parent_id,
            model_provider=row.model_provider,
            model_name=row.model_name,
            prompt_version=row.prompt_version,
            latency_ms=payload.get("latency_ms"),
            error=row.error,
            created_at=row.created_at,
            finished_at=row.finished_at,
        )

    async def _fresh(self, request_fresh: bool) -> str | None:
        if not request_fresh:
            return None
        if self._refresh is None:
            return "A fresh check was requested, but refresh is not configured. This answer uses stored evidence."
        try:
            await self._refresh.run(
                RefreshTrigger.MANUAL,
                source_slugs=[NEWS_SLUG, *(feed.slug for feed in EDITORIAL_FEEDS)],
                extraction_limit=0,
            )
        except RefreshAlreadyRunningError:
            return "A refresh was already running. This answer uses stored evidence."
        except RefreshTooSoonError:
            return "A refresh ran moments ago. This answer uses stored evidence."
        except Exception:  # noqa: BLE001
            logger.warning("Fresh check before Ask Paddock failed")
            return "The fresh source check failed. This answer uses stored evidence."
        return None


def _body(row: NewsRow) -> str:
    metadata = row.item.raw_metadata or {}
    text = metadata.get("article_text") if isinstance(metadata, dict) else None
    return fold(text[:2000]) if isinstance(text, str) else ""


def _rank(
    rows: list[NewsRow],
    *,
    tokens: list[str],
    phrases: list[str],
    pairs: set[tuple[str, str]],
    story_id: UUID | None,
    prior_ids: set[UUID],
    entities: dict[UUID, set[tuple[str, str]]],
) -> list[NewsRow]:
    scored: list[tuple[float, NewsRow]] = []
    for row in rows:
        title = fold(row.item.title)
        excerpt = fold(row.item.normalized_text or "")
        body = _body(row)
        score = 0.0
        for phrase in phrases:
            if phrase in title:
                score += 8
            elif phrase in excerpt or phrase in body:
                score += 4
        for token in tokens:
            if token in title:
                score += 3
            elif token in excerpt or token in body:
                score += 1
        score += 2 * len(pairs & entities.get(row.item.id, set()))
        if story_id is not None and row.story_id == story_id:
            score += 5
        if row.item.id in prior_ids:
            score += 3
        scored.append((score, row))
    scored.sort(key=lambda pair: (pair[0], pair[1].event_at), reverse=True)
    if tokens or pairs:
        scored = [pair for pair in scored if pair[0] > 0]
    return [row for score, row in scored]


def _snippets(rows: list[NewsRow], claims, stories: dict[UUID, UUID]) -> list[EvidenceSnippet]:
    snippets = []
    for index, row in enumerate(rows, start=1):
        item_claims = claims.get(row.item.id, [])[:4]
        story = stories.get(row.item.id)
        metadata = row.item.raw_metadata or {}
        article = metadata.get("article_text") if isinstance(metadata, dict) else None
        excerpt = article[:1200] if isinstance(article, str) and article.strip() else (row.item.normalized_text or "")[:600]
        snippets.append(
            EvidenceSnippet(
                label=f"S{index}",
                source_item_id=str(row.item.id),
                title=row.item.title,
                publisher=row.source.name,
                event_at=row.event_at.isoformat(),
                excerpt=excerpt or None,
                claims=tuple((claim.claim_text, claim.evidence_excerpt or "") for claim in item_claims),
                story_id=str(story) if story else None,
                url=row.item.canonical_url,
            )
        )
    return snippets


def _payload(validated: ValidatedAnswer, latency: int | None) -> dict:
    def dump(statements):
        return [{"text": item.text, "citations": item.citations, "kind": item.kind} for item in statements]

    return {
        "facts": dump(validated.facts),
        "inferences": dump(validated.inferences),
        "unresolved": validated.unresolved,
        "omitted": validated.omitted,
        "latency_ms": latency,
    }


def _evidence_out(link, row: NewsRow | None, claims, stories: dict[UUID, UUID]) -> EvidenceOut:
    assert row is not None
    excerpts = [claim.evidence_excerpt for claim in claims if claim.evidence_excerpt]
    if row.item.normalized_text and row.item.normalized_text not in excerpts:
        excerpts.insert(0, row.item.normalized_text[:400])
    return EvidenceOut(
        label=link.citation_label,
        source_item_id=row.item.id,
        title=row.item.title,
        url=row.item.canonical_url,
        publisher=row.source.name,
        published_at=row.item.published_at,
        event_at=row.event_at,
        excerpt=row.item.normalized_text,
        supporting_excerpts=excerpts[:4],
        story_id=stories.get(row.item.id),
        used_in_answer=link.used_in_answer,
    )
