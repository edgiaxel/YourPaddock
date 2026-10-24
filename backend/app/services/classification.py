"""Reporting label (official / confirmed / analysis / rumour) and rule-based category.

The label describes how the ORIGINAL reporting presents its information. It is decided by code
from two inputs: the publisher's source type and the wording of the item itself. The model's
reading (``model_reporting``) can only refine that, under these rules:

* ``rumour`` needs unconfirmed-reporting language in the item text ("reportedly", "rumoured",
  "linked with", ...). A model saying "unconfirmed" without such language is not enough, and
  model uncertainty/confidence is never an input. A report *denying* a rumour is news.
* ``official`` needs an official publisher (official/FIA/team source). An editorial outlet
  reporting an announcement is ``confirmed`` news, not an official announcement.
* ``analysis`` comes from headline markers (preview, betting, question headlines, ...) or the
  model reading the piece as analysis/opinion/preview.
"""

import re
from dataclasses import dataclass

from app.core.text import fold
from app.db.enums import ReportLabel, SourceType, StoryCategory

OFFICIAL_SOURCE_TYPES = frozenset({SourceType.OFFICIAL.value, SourceType.FIA.value, SourceType.TEAM.value})

_RUMOUR = re.compile(
    r"\b(rumou?rs?|rumou?red|reportedly|speculation|speculated|linked (?:with|to)|in talks|"
    r"tipped (?:to|for)|understood to|sources? (?:say|says|suggest|suggests|claim|claims)|"
    r"according to reports|poised to|set to (?:join|leave|replace|sign|move)|could (?:join|replace|leave))\b"
)
_DENIAL = re.compile(
    r"\b(denies|denied|deny|dismiss(?:es|ed)?|rejects?|rejected|quash(?:es|ed)?|rules? out|ruled out|"
    r"shuts? down|not true)\b"
)
_ANALYSIS_TITLE = re.compile(
    r"\b(analysis|preview|review|opinion|column|explained|explainer|debrief|verdict|ratings|"
    r"power rankings|talking points|winners and losers|things we learned|what we learned|by the numbers|"
    r"in numbers|tech talk|tech tuesday|bets?|betting|tips|predictions?|quiz|podcast|gallery|fantasy|"
    r"what to expect|how to watch)\b"
)
_OFFICIAL_TITLE = re.compile(
    r"\b(announces?|announced|officially|official statement|statement|stewards'? decision|decision|"
    r"penalty|penalties|disqualified|calendar|regulations?|technical directive)\b"
)

_CATEGORY_RULES: list[tuple[StoryCategory, re.Pattern[str]]] = [
    (StoryCategory.FIA_REGULATION, re.compile(
        r"\b(fia|stewards?|penalt(?:y|ies)|regulations?|technical directive|cost cap|budget cap|"
        r"disqualif\w*|investigation|appeal)\b")),
    (StoryCategory.TECHNICAL, re.compile(
        r"\b(upgrades?|floor|front wing|rear wing|sidepods?|power units?|engines?|aero\w*|set-?up|"
        r"downforce|chassis|tyres?|tires?|cooling|suspension|car concept)\b")),
    (StoryCategory.RESULT, re.compile(
        r"\b(wins?|won|victory|podium|pole position|takes pole|on pole|race result|classification|"
        r"championship lead|clinch\w*|title)\b")),
    (StoryCategory.RACE_WEEKEND, re.compile(
        r"\b(practice|fp[123]|qualifying|sprint|grand prix|gp|preview|weekend|session|timetable|schedule)\b")),
]


@dataclass(frozen=True)
class LabelDecision:
    label: ReportLabel
    basis: str


def classify_label(
    *, source_type: str, title: str, excerpt: str | None, model_reporting: str | None = None
) -> LabelDecision:
    title_f = fold(title)
    excerpt_f = fold(excerpt or "")
    official_source = source_type in OFFICIAL_SOURCE_TYPES
    publisher = "official publisher" if official_source else "editorial publisher"

    denial = bool(_DENIAL.search(title_f))
    if _RUMOUR.search(title_f) and not denial:
        return LabelDecision(ReportLabel.RUMOUR, "Headline presents the information as unconfirmed.")
    if (
        model_reporting == "unconfirmed_report"
        and _RUMOUR.search(excerpt_f)
        and not denial
        and not _DENIAL.search(excerpt_f)
    ):
        return LabelDecision(ReportLabel.RUMOUR, "Item text describes unconfirmed reports.")

    if _ANALYSIS_TITLE.search(title_f) or title.rstrip().endswith("?"):
        return LabelDecision(ReportLabel.ANALYSIS, "Headline marks analysis, preview or opinion content.")
    if source_type in (SourceType.FIA.value, SourceType.TEAM.value):
        return LabelDecision(ReportLabel.OFFICIAL, "Published by the governing body or team itself.")
    if official_source and _OFFICIAL_TITLE.search(title_f):
        return LabelDecision(ReportLabel.OFFICIAL, "Official publisher; headline reports an announcement or decision.")
    if model_reporting in ("analysis_or_opinion", "preview"):
        return LabelDecision(ReportLabel.ANALYSIS, f"Model read the piece as analysis/preview ({publisher}).")
    if official_source and model_reporting == "official_statement":
        return LabelDecision(ReportLabel.OFFICIAL, "Official publisher; model read it as an official statement.")
    return LabelDecision(ReportLabel.CONFIRMED, f"Reported as fact by an {publisher}.")


def rule_category(title: str, excerpt: str | None, *, has_team_or_driver: bool) -> StoryCategory:
    title_f = fold(title)
    text_f = f"{title_f} {fold(excerpt or '')}"
    for category, pattern in _CATEGORY_RULES:
        if pattern.search(title_f):
            return category
    for category, pattern in _CATEGORY_RULES:
        if pattern.search(text_f):
            return category
    return StoryCategory.TEAM_DRIVER if has_team_or_driver else StoryCategory.OTHER


def item_importance(label: ReportLabel, category: StoryCategory, model_importance: int | None) -> int:
    """Deterministic 1-5 ranking hint. The model's score is one input, bounded by the label."""
    base = 3 if label in (ReportLabel.OFFICIAL, ReportLabel.CONFIRMED) else 2
    score = round((base + model_importance) / 2) if model_importance else base
    if label == ReportLabel.RUMOUR:
        score = min(score, 3)
    if category == StoryCategory.OTHER:
        score = min(score, 2)
    return max(1, min(5, score))
