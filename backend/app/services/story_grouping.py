"""Deterministic, conservative rules for putting an item into an existing story.

An item joins a story only with positive evidence that both concern the same development:

* ``identical_text``: the same excerpt text (syndicated/duplicate article), or
* ``near_duplicate_headline``: headlines share most of their content words, or
* ``shared_entities_and_headline``: at least two shared specific entities (drivers, constructors,
  races) AND overlapping headline wording AND (when both are known) the same category.

Sharing a race alone (e.g. two different stories from the same Grand Prix) is not enough.
Otherwise the item starts its own story. Grouping is sticky: once linked, an item is not moved.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.core.text import fold

GROUPING_WINDOW = timedelta(days=10)
NEAR_DUPLICATE_THRESHOLD = 0.6
SHARED_ENTITY_HEADLINE_THRESHOLD = 0.3
MIN_SHARED_ENTITIES = 2
MIN_IDENTICAL_TEXT_CHARS = 60

_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a an and are as at be been but by for from has have he her his in into is it its of on or "
    "our out over she so than that the their them they this to up was we were what when where which "
    "who why will with after before about amid against new says said f1 formula one gp grand prix "
    "how can could not no more most first last".split()
)
SPECIFIC_ENTITY_TYPES = frozenset({"driver", "constructor", "race"})


def headline_tokens(title: str) -> frozenset[str]:
    tokens = set()
    for token in _TOKEN.findall(fold(title)):
        if token in _STOPWORDS or len(token) < 3:
            continue
        # Light stemming so "upgrade"/"upgrades" and "struggle"/"struggles" match.
        if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        tokens.add(token)
    return frozenset(tokens)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass(frozen=True)
class ItemFeatures:
    item_id: str
    title: str
    excerpt: str | None
    category: str | None
    entities: frozenset[tuple[str, str]]  # (entity_type, entity_key)
    event_at: datetime
    tokens: frozenset[str] = field(default=frozenset())

    @classmethod
    def build(cls, *, item_id: str, title: str, excerpt: str | None, category: str | None,
              entities: frozenset[tuple[str, str]], event_at: datetime) -> "ItemFeatures":
        return cls(item_id, title, excerpt, category, entities, event_at, headline_tokens(title))

    @property
    def specific_entities(self) -> frozenset[tuple[str, str]]:
        return frozenset(e for e in self.entities if e[0] in SPECIFIC_ENTITY_TYPES)


@dataclass(frozen=True)
class StoryCandidate:
    story_id: str
    items: tuple[ItemFeatures, ...]


@dataclass(frozen=True)
class GroupingDecision:
    story_id: str
    reason: str
    score: float


def compare(item: ItemFeatures, other: ItemFeatures) -> tuple[str, float] | None:
    """The strongest grouping reason between two items, or None if they are not the same development."""
    if abs(item.event_at - other.event_at) > GROUPING_WINDOW:
        return None
    if item.excerpt and other.excerpt:
        a, b = fold(item.excerpt), fold(other.excerpt)
        if len(a) >= MIN_IDENTICAL_TEXT_CHARS and a == b:
            return "identical_text", 1.0
    similarity = jaccard(item.tokens, other.tokens)
    if similarity >= NEAR_DUPLICATE_THRESHOLD and min(len(item.tokens), len(other.tokens)) >= 3:
        return "near_duplicate_headline", similarity
    shared = item.specific_entities & other.specific_entities
    categories_agree = item.category is None or other.category is None or item.category == other.category
    if len(shared) >= MIN_SHARED_ENTITIES and similarity >= SHARED_ENTITY_HEADLINE_THRESHOLD and categories_agree:
        return "shared_entities_and_headline", similarity
    return None


def choose_story(item: ItemFeatures, candidates: list[StoryCandidate]) -> GroupingDecision | None:
    """Best matching story (highest score; ties broken by story id for determinism)."""
    best: GroupingDecision | None = None
    for candidate in candidates:
        for other in candidate.items:
            if other.item_id == item.item_id:
                continue
            match = compare(item, other)
            if match is None:
                continue
            reason, score = match
            if best is None or (score, candidate.story_id) > (best.score, best.story_id):
                best = GroupingDecision(candidate.story_id, reason, round(score, 3))
    return best
