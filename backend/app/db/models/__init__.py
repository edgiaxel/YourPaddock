"""Importing this package registers every model on ``Base.metadata`` (needed by Alembic)."""

from app.db.models.analysis import ItemEntity, ItemExtraction
from app.db.models.briefings import Briefing, BriefingStory
from app.db.models.f1 import (
    Circuit,
    Constructor,
    ConstructorStanding,
    Driver,
    DriverStanding,
    Race,
    RaceResult,
    RaceSession,
    Season,
)
from app.db.models.runs import Investigation, InvestigationEvidence, RefreshRun, RefreshRunSource
from app.db.models.sources import Source, SourceItem, SourceItemVersion
from app.db.models.stories import Claim, Story, StoryItem

__all__ = [
    "Briefing",
    "BriefingStory",
    "Circuit",
    "Claim",
    "Constructor",
    "ConstructorStanding",
    "Driver",
    "DriverStanding",
    "Investigation",
    "InvestigationEvidence",
    "ItemEntity",
    "ItemExtraction",
    "Race",
    "RaceResult",
    "RaceSession",
    "RefreshRun",
    "RefreshRunSource",
    "Season",
    "Source",
    "SourceItem",
    "SourceItemVersion",
    "Story",
    "StoryItem",
]
