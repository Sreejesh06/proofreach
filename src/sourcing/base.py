"""Core discovery provider abstractions and region-ranking utilities for Proofreach."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from itertools import islice
from typing import Iterable, Iterator, Optional


@dataclass(frozen=True)
class Lead:
    """Candidate startup target discovered from a public feed or directory."""

    url: str
    source: str
    name_hint: Optional[str] = None
    context: Optional[str] = None
    regions: tuple[str, ...] = ()
    founders_url: Optional[str] = None


def parse_preferences(raw: str) -> tuple[str, ...]:
    """Normalize a comma-separated region preference list into unique lowercase tokens."""
    ordered: list[str] = []
    seen: set[str] = set()
    for token in (raw or "").split(","):
        cleaned = token.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return tuple(ordered)


def region_rank(regions: Iterable[str], preferences: tuple[str, ...]) -> int:
    """Return the lowest matching preference index, or `len(preferences)` when unmatched."""
    normalized = {str(item).strip().lower() for item in regions if str(item).strip()}
    for idx, target in enumerate(preferences):
        if target in normalized:
            return idx
    return len(preferences)


class BaseSourcingProvider(ABC):
    """Abstract lazy stream of startup leads for a discovery channel."""

    name: str

    @abstractmethod
    def iter_leads(self) -> Iterator[Lead]:
        """Yield discovered leads lazily and swallow upstream transport errors cleanly."""

    def fetch(self, limit: int) -> list[Lead]:
        """Collect at most `limit` leads from `iter_leads()`."""
        if limit <= 0:
            return []
        return list(islice(self.iter_leads(), limit))
