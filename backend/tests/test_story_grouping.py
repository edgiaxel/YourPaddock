from datetime import UTC, datetime, timedelta

from app.services.story_grouping import ItemFeatures, StoryCandidate, choose_story, compare


T0 = datetime(2099, 3, 1, 12, 0, tzinfo=UTC)


def feat(*, item_id: str, title: str, excerpt: str | None = None, category: str = "technical",
         entities: frozenset[tuple[str, str]] | None = None, event_at: datetime = T0) -> ItemFeatures:
    return ItemFeatures.build(
        item_id=item_id, title=title, excerpt=excerpt, category=category,
        entities=entities or frozenset(), event_at=event_at,
    )


def test_identical_excerpt_groups():
    text = "The team has confirmed a revised floor will run in Friday practice at the Testland Grand Prix."
    a = feat(item_id="1", title="Team confirms new floor", excerpt=text)
    b = feat(item_id="2", title="New floor confirmed by the team", excerpt=text)
    assert compare(a, b) == ("identical_text", 1.0)


def test_near_duplicate_headline_groups():
    a = feat(item_id="1", title="Ferrari brings new floor upgrade to Bahrain")
    b = feat(item_id="2", title="Ferrari bring new floor upgrades to Bahrain")
    match = compare(a, b)
    assert match is not None and match[0] == "near_duplicate_headline"


def test_shared_race_alone_does_not_group():
    race = frozenset({("race", "bahrain")})
    a = feat(item_id="1", title="Hamilton takes pole in Bahrain", category="result", entities=race)
    b = feat(item_id="2", title="Stewards investigate a Turn 1 clash", category="fia_regulation", entities=race)
    assert compare(a, b) is None


def test_shared_entities_and_headline_groups():
    ents = frozenset({("driver", "hamilton"), ("constructor", "ferrari")})
    a = feat(item_id="1", title="Hamilton close to Ferrari seat", entities=ents, category="team_driver")
    b = feat(item_id="2", title="Hamilton Ferrari seat talks continue", entities=ents, category="team_driver")
    match = compare(a, b)
    assert match is not None and match[0] == "shared_entities_and_headline"


def test_outside_window_does_not_group():
    text = "The team has confirmed a revised floor will run in Friday practice at the Testland Grand Prix."
    a = feat(item_id="1", title="Team confirms new floor", excerpt=text, event_at=T0)
    b = feat(item_id="2", title="Team confirms new floor", excerpt=text, event_at=T0 + timedelta(days=20))
    assert compare(a, b) is None


def test_choose_story_picks_highest_score():
    text = "The team has confirmed a revised floor will run in Friday practice at the Testland Grand Prix."
    item = feat(item_id="new", title="Team confirms new floor", excerpt=text)
    weak = StoryCandidate("story-weak", (feat(item_id="w", title="Unrelated technical note"),))
    strong = StoryCandidate("story-strong", (feat(item_id="s", title="Other title", excerpt=text),))
    decision = choose_story(item, [weak, strong])
    assert decision is not None
    assert decision.story_id == "story-strong"
    assert decision.reason == "identical_text"
