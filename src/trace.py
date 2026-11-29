"""Per-company execution telemetry for pipeline runs."""

from __future__ import annotations

import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator, Optional


@dataclass
class Trace:
    """Captures latency, token counts, and extraction diagnostics for a single target."""

    domain: str
    source: str
    outcome: str = ""
    detail: str = ""
    pages: int = 0
    text_chars: int = 0
    truncated: bool = False
    model: str = ""
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    founder_in_text: Optional[bool] = None
    email_source: str = ""
    ms: dict[str, int] = field(default_factory=dict)

    @contextmanager
    def timed(self, step: str) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        finally:
            self.ms[step] = round((time.perf_counter() - started) * 1000)


def name_in_text(first: Optional[str], last: Optional[str], text: str) -> Optional[bool]:
    """Verify whether an extracted founder name appears verbatim in the scraped text."""
    if not first:
        return None
    full_name = " ".join(part for part in (first, last) if part)
    pattern = rf"\b{re.escape(full_name)}\b"
    return re.search(pattern, text, re.IGNORECASE) is not None
