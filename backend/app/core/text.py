"""Text folding shared by grounding checks, entity matching and story grouping."""

import re
import unicodedata

_WS = re.compile(r"\s+")
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201c": '"', "\u201d": '"',
                         "\u2013": "-", "\u2014": "-", "\u00a0": " "})


def fold(text: str) -> str:
    """Accent-free, case-folded, quote-normalised, whitespace-collapsed text.

    "Hülkenberg’s  ‘undriveable’ car" -> "hulkenberg's 'undriveable' car"
    """
    decomposed = unicodedata.normalize("NFKD", text.translate(_QUOTES))
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _WS.sub(" ", stripped).strip().casefold()


def contains_phrase(haystack_folded: str, phrase: str) -> bool:
    """Whole-word match of ``phrase`` inside already-folded text."""
    needle = fold(phrase)
    if not needle:
        return False
    return re.search(rf"(?<![\w]){re.escape(needle)}(?![\w])", haystack_folded) is not None
