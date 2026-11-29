"""Linear-time (`O(N)`, ReDoS-safe) AI-slop pattern detector based on Peter Yang's `no-ai-slop` skill.

Implements named pattern detection across 19 prose & formatting anti-patterns without rewriting, numeric
scoring, or guessing AI authorship. Ignores fenced code blocks, inline code spans, and URLs, and preserves
natural spoken human voice ("I think", "maybe", "to be honest").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

SlopContext = Literal["auto", "short", "document"]

# Mask inline code spans, full URLs, and bare startup/repo domains in strictly O(N) linear time.
_INLINE_CODE_RE = re.compile(r"`[^`\n]{1,240}`")
_URL_RE = re.compile(
    r"https?://[^\s,;)>\]]+"
    r"|(?<![a-z0-9.-])(?:[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?\.){1,3}"
    r"(?:com|io|dev|ai|xyz|so|app|co|org|net|sh|me|edu|in|uk|tech|cloud|gg)\b"
    r"(?:/[A-Za-z0-9_./~%+-]{1,120})?",
    re.I,
)
_URL_FAST_HINTS: tuple[str, ...] = (
    "://", ".com", ".io", ".dev", ".ai", ".xyz", ".so", ".app", ".co",
    ".org", ".net", ".sh", ".me", ".edu", ".in", ".uk", ".tech", ".cloud", ".gg",
)
_BOLD_SPAN_RE = re.compile(r"\*\*[^*\n]{1,80}\*\*")
_LIST_BOLD_LEAD_RE = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+\*\*[^*\n]{1,80}\*\*")
_SPACED_EN_DASH_RE = re.compile(r"\s\u2013\s")

# Maximum slice length scanned per regex pass on a single ultra-long line (overlap 96 chars).
_WINDOW_SIZE = 4096
_WINDOW_STEP = 4000


@dataclass(frozen=True)
class SlopFinding:
    pattern: str
    line_number: int
    quote: str
    matched: str
    fix: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "pattern": self.pattern,
            "line_number": self.line_number,
            "quote": self.quote,
            "matched": self.matched,
            "fix": self.fix,
        }


@dataclass(frozen=True)
class _PatternRule:
    name: str
    regex: re.Pattern[str]
    js_source: str
    js_flags: str
    fix: str
    fast_hints: tuple[str, ...] = ()


def _compile_rules() -> tuple[_PatternRule, ...]:
    banned_words_pat = (
        r"\b(?:"
        r"delve(?:s|d|ing)?|foster(?:s|ed|ing)?|leverage(?:s|d|ing)?|utilize(?:s|d|ing)?|"
        r"facilitate(?:s|d|ing)?|empower(?:s|ed|ing)?|streamline(?:s|d|ing)?|robust|"
        r"cutting[- ]edge|paradigm(?:\s+shift)?|game[- ]changer|this is huge|"
        r"this changes everything|tapestry|realm|beacon|multifaceted|meticulous(?:ly)?|"
        r"intricate|paramount|transformative|elevate(?:s|d|ing)?|embark(?:s|ed|ing)?|"
        r"supercharge(?:s|d|ing)?|harness(?:es|ed|ing)?|ever[- ]evolving|"
        r"bespoke|publication[- ]grade|ultra[- ]clean|seamless(?:ly)?|synerg(?:y|ies|ize)|"
        r"spearheaded|thrilled|delighted|fascinating|impressive|impressed by|blown away|"
        r"groundbreaking|revolution(?:ary|izing|ize)|resonated|deeply admire|huge admirer|"
        r"passionate about|pick your brain|jam on|world[- ]class|best[- ]in[- ]class|"
        r"next[- ]gen(?:eration)?|touching base|excited to reach out|just reaching out|"
        r"writing to express|i love how|loved reading|huge fan|"
        r"love what you(?:'re| are) building|"
        r"(?:i )?hope this (?:email |message |note )?finds you|"
        r"hope you(?:'re| are) doing well|hope all is well"
        r")\b"
    )
    empty_phrases_pat = (
        r"\b(?:"
        r"it(?:'s| is) worth noting|it(?:'s| is) important to note|at the end of the day|"
        r"when it comes to|at its core|in today's world|in the age of|in the world of|"
        r"the reality is|the truth is|in terms of|with regard to|in order to|"
        r"going forward|in this article|let's dive in|furthermore|moreover|that being said"
        r")\b"
    )
    empty_adverbs_pat = r"\b(?:fundamentally|crucially|importantly|inherently|inevitably)\b"
    throat_clearing_pat = (
        r"\b(?:"
        r"here(?:'s| is) the thing|here(?:'s| is) what i mean|let me be clear|"
        r"i(?:'ll| will) be honest|the uncomfortable truth is"
        r")\b"
    )
    faux_insight_pat = (
        r"\b(?:"
        r"this is the part most people skip|what most people get wrong|what most people miss|"
        r"what everyone gets wrong|here(?:'s| is) what nobody tells you|the part everyone misses|"
        r"most people don't realize|what nobody talks about"
        r")\b"
    )
    binary_contrast_pat = (
        r"(?:"
        r"\b(?:(?:this|it|that)\s+(?:is\s+not|isn't)|(?:it's|that's)\s+not)\s+(?:just\s+)?[^.!?\n]{1,60}[.,;]\s*(?:it(?:'s|\s+is)|this\s+is|that(?:'s|\s+is))\b|"
        r"\b[a-z0-9][a-z0-9 '-]{0,30}\s+(?:is\s+not|isn't|are\s+not|aren't|was\s+not|wasn't)\s+[^.!?\n]{1,60}[.,;]\s*(?:it(?:'s|\s+is|\s+was)|they(?:'re|\s+are)|this\s+is|that(?:'s|\s+is))\b|"
        r"\b(?:don't|do\s+not|doesn't|does\s+not)\s+(?:have|need)\s+[^.!?\n]{1,45}(?:[,;.]|\s+[-—]\s+)\s*(?:they|we|you|it)\s+(?:have|has|need|needs)\b|"
        r"\bthe\s+(?:question|problem|issue|goal|point)\s+(?:is\s+not|isn't)\s+[^.!?\n]{1,60}[.,;]\s*it(?:'s|\s+is)\b|"
        r"\bit(?:'s|\s+is)\s+not\s+just\s+[^.!?\n]{1,50}(?:[,;]\s*it(?:'s|\s+is)|\s+[-—]\s*it(?:'s|\s+is)|\s+but)\b|"
        r"\bnot\s+about\s+[^.!?\n]{1,45}[,;.]\s*(?:it(?:'s|\s+is)\s+about)\b"
        r")"
    )
    negative_listing_pat = (
        r"(?:^|[.!?]\s+)not\s+(?:a\s+|an\s+)?[a-z0-9][^.!?\n]{1,40}\.\s+"
        r"(?:not\s+(?:a\s+|an\s+)?[a-z0-9][^.!?\n]{1,40}\.|(?:a|an)\s+[a-z0-9][^.!?\n]{1,40}\.)"
    )
    colon_reveal_pat = (
        r"(?:^|[.!?]\s+)[Tt]he\s+(?:best\s+part|worst\s+part|secret|catch|twist|trick|upshot|"
        r"lesson|answer|result|takeaway|detail(?:\s+that\s+[A-Za-z ]{1,24})?)\s*:\s+[a-z]"
    )
    superficial_ing_pat = (
        r",\s*(?:highlighting|underscoring|showcasing|cementing|exemplifying|signaling|"
        r"reflecting\s+(?:a|the|our|their|its))\b"
    )
    importance_puffery_pat = (
        r"\b(?:"
        r"(?:stands|serves)\s+as\s+a\s+testament|is\s+a\s+testament\s+to|"
        r"marks\s+a\s+pivotal\s+moment|plays\s+a\s+(?:vital|pivotal|crucial|key)\s+role|"
        r"solidifies\s+its\s+position|underscores\s+its\s+(?:significance|importance)|"
        r"cannot\s+be\s+overstated"
        r")\b"
    )
    interpretive_meta_pat = (
        r"\b(?:"
        r"that last part matters more than it sounds|the key point is|as you can see|"
        r"this distinction matters|read that again|let that sink in|in other words,"
        r")"
    )
    weasel_attribution_pat = (
        r"\b(?:"
        r"experts agree|industry reports suggest|many argue|widely regarded as|"
        r"studies show|researchers have shown|some might say"
        r")\b"
    )
    fake_strong_verbs_pat = (
        r"\b(?:"
        r"serves as (?:a|an|the)|acts as a centralized|functions as a hub|"
        r"boasts (?:a|an)|stands at the forefront|paves the way for"
        r")\b"
    )
    rhetorical_setup_pat = (
        r"(?:"
        r"\bwhat if i told you\b|\bthink about it\s*:|\bplot twist\s*:|\bspoiler alert\s*:|"
        r"\bsound familiar\?"
        r")"
    )
    dramatic_fragment_pat = (
        r"(?:"
        r"\bthat(?:'s| is) it\.\s+that(?:'s| is) the whole (?:thing|point|post|story)\.|"
        r"(?:^|[.!?]\s+)and\s+[a-z0-9][^.!?\n]{1,35}\.\s+and\s+[a-z0-9][^.!?\n]{1,35}\."
        r")"
    )
    summary_ending_pat = (
        r"(?:^|[.!?]\s+)(?:in conclusion|to summarize|in summary|ultimately|overall|all in all|to wrap up)\s*,"
    )

    specs: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
        (
            "banned_words",
            banned_words_pat,
            "Cut the AI-slop word or cliché and state a concrete fact, mechanism, or number.",
            (),
        ),
        (
            "empty_phrases",
            empty_phrases_pat,
            "Cut this filler phrase and start with the point.",
            (
                "worth noting", "important to note", "end of the day", "when it comes to",
                "at its core", "today's world", "age of", "world of", "reality is", "truth is",
                "in terms of", "with regard", "in order to", "going forward", "this article",
                "dive in", "furthermore", "moreover", "being said",
            ),
        ),
        (
            "empty_adverbs",
            empty_adverbs_pat,
            "Drop the inflated adverb unless it carries real contrast.",
            ("fundamentally", "crucially", "importantly", "inherently", "inevitably"),
        ),
        (
            "throat_clearing",
            throat_clearing_pat,
            "Cut the throat-clearing opener and state the claim directly.",
            ("here", "let me", "be honest", "uncomfortable"),
        ),
        (
            "faux_insight",
            faux_insight_pat,
            "Drop the lone-expert setup and let the fact stand on its own.",
            ("most people", "nobody", "everyone misses", "everyone gets wrong"),
        ),
        (
            "binary_contrast",
            binary_contrast_pat,
            "State what it IS directly instead of framing a 'not X, it's Y' contrast.",
            (
                "is not ", "isn't ", "are not ", "aren't ", "was not ", "wasn't ",
                "it's not ", "that's not ", "not just ", "not about ",
                "don't have ", "do not have ", "doesn't have ", "does not have ",
                "don't need ", "doesn't need ",
            ),
        ),
        (
            "negative_listing",
            negative_listing_pat,
            "Skip the 'Not X. Not Y.' buildup and name what it actually is.",
            ("not ",),
        ),
        (
            "colon_reveal",
            colon_reveal_pat,
            "Rewrite as a plain sentence instead of a dramatic lowercase colon reveal.",
            (":",),
        ),
        (
            "superficial_ing",
            superficial_ing_pat,
            "Cut the trailing '-ing' commentary or state the concrete effect.",
            ("highlighting", "underscoring", "showcasing", "cementing", "exemplifying", "signaling", "reflecting"),
        ),
        (
            "importance_puffery",
            importance_puffery_pat,
            "State the plain fact and let the reader judge why it matters.",
            ("testament", "pivotal", "role", "solidifies", "significance", "importance", "overstated"),
        ),
        (
            "interpretive_metadiscourse",
            interpretive_meta_pat,
            "Delete the aside telling the reader what to notice.",
            ("matters", "key point", "as you can see", "read that", "sink in", "other words"),
        ),
        (
            "weasel_attribution",
            weasel_attribution_pat,
            "Name the specific source or cut the claim.",
            ("experts", "reports", "many argue", "widely", "studies", "researchers", "some might"),
        ),
        (
            "fake_strong_verbs",
            fake_strong_verbs_pat,
            "Use 'is', 'has', or a direct verb instead of inflated verb padding.",
            ("serves as", "acts as", "functions as", "boasts", "forefront", "paves"),
        ),
        (
            "rhetorical_setup",
            rhetorical_setup_pat,
            "Drop the rhetorical setup and make the point directly.",
            ("what if", "think about", "plot twist", "spoiler", "sound familiar"),
        ),
        (
            "dramatic_fragment",
            dramatic_fragment_pat,
            "Use a complete sentence instead of stacked dramatic fragments.",
            ("that's it", "that is it", "and "),
        ),
        (
            "summary_ending",
            summary_ending_pat,
            "Cut the summary transition and end on the last concrete point or next action.",
            ("conclusion", "summarize", "summary", "ultimately", "overall", "all in all", "wrap up"),
        ),
    )
    return tuple(
        _PatternRule(
            name=name,
            regex=re.compile(pat, 0 if name == "colon_reveal" else re.I),
            js_source=pat,
            js_flags="" if name == "colon_reveal" else "i",
            fix=fix,
            fast_hints=hints,
        )
        for name, pat, fix, hints in specs
    )


RULES: tuple[_PatternRule, ...] = _compile_rules()

CLIENT_SLOP_RULES: list[dict[str, str]] = [
    {"pattern": r.name, "regex": r.js_source, "flags": r.js_flags, "fix": r.fix}
    for r in RULES
]


def _has_heading_emoji(line: str) -> str:
    stripped = line.lstrip()
    if not stripped.startswith("#"):
        return ""
    for ch in stripped:
        code = ord(ch)
        if (0x2600 <= code <= 0x27BF) or (0x1F300 <= code <= 0x1FAFF):
            return ch
    return ""


def _trim_quote(line: str, limit: int = 160) -> str:
    clean = line.strip()
    return clean if len(clean) <= limit else clean[: limit - 3] + "..."


def _mask_code_and_urls(line: str) -> str:
    masked = _INLINE_CODE_RE.sub(" code ", line) if "`" in line else line
    low = masked.lower()
    if any(h in low for h in _URL_FAST_HINTS):
        masked = _URL_RE.sub(" url ", masked)
    if "\u2018" in masked or "\u2019" in masked:
        masked = masked.replace("\u2018", "'").replace("\u2019", "'")
    return masked


def _iter_windows(text: str):
    if len(text) <= _WINDOW_SIZE:
        yield text
        return
    pos = 0
    while pos < len(text):
        yield text[pos : pos + _WINDOW_SIZE]
        pos += _WINDOW_STEP


def detect_slop(
    text: str,
    *,
    context: SlopContext = "auto",
    max_findings: int = 100,
) -> list[SlopFinding]:
    """Scan `text` in `O(N)` linear time and return structured `no-ai-slop` findings."""
    if not text or not text.strip():
        return []

    resolved_context: Literal["short", "document"]
    if context == "auto":
        word_estimate = len(text.split())
        has_md_headings = "\n#" in text or text.lstrip().startswith("#")
        resolved_context = "document" if (word_estimate > 200 or has_md_headings) else "short"
    else:
        resolved_context = context

    findings: list[SlopFinding] = []
    em_dash_lines: list[tuple[int, str, str]] = []
    in_fence = False
    fence_marker = ""

    for line_num, raw_line in enumerate(text.splitlines(), start=1):
        if len(findings) >= max_findings:
            break

        lstripped = raw_line.lstrip()
        if lstripped.startswith(("```", "~~~")):
            marker = lstripped[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            continue

        if in_fence or not lstripped:
            continue

        # 1. Formatting check: emoji in Markdown headings
        emoji_hit = _has_heading_emoji(raw_line)
        if emoji_hit:
            findings.append(
                SlopFinding(
                    pattern="emoji_heading",
                    line_number=line_num,
                    quote=_trim_quote(raw_line),
                    matched=emoji_hit,
                    fix="Remove decorative emojis from Markdown headings.",
                )
            )
            if len(findings) >= max_findings:
                break

        masked_line = _mask_code_and_urls(raw_line)

        # 2. Formatting check: decorative mid-sentence bolding (`2+` bold spans in plain prose or after bullet label)
        if "**" in masked_line and not lstripped.startswith(("#", "|", ">")):
            prose_tail = _LIST_BOLD_LEAD_RE.sub("", masked_line, count=1)
            bold_hits = _BOLD_SPAN_RE.findall(prose_tail[:_WINDOW_SIZE])
            if len(bold_hits) >= 2:
                findings.append(
                    SlopFinding(
                        pattern="decorative_bold",
                        line_number=line_num,
                        quote=_trim_quote(raw_line),
                        matched=", ".join(bold_hits[:2]),
                        fix="Remove mid-sentence bolding and let concrete nouns and verbs carry emphasis.",
                    )
                )
                if len(findings) >= max_findings:
                    break

        # 3. Em-dash / spaced en-dash tracking (`0` allowed in short copy, `<= 2` in long documents)
        if "\u2014" in masked_line or _SPACED_EN_DASH_RE.search(masked_line):
            dash_count = masked_line.count("\u2014") + len(_SPACED_EN_DASH_RE.findall(masked_line))
            for _ in range(dash_count):
                em_dash_lines.append((line_num, _trim_quote(raw_line), "\u2014" if "\u2014" in masked_line else "\u2013"))

        # 4. Prose & structural rules across bounded windows (1 finding per rule per line)
        masked_lower = masked_line.lower()
        for rule in RULES:
            if rule.fast_hints and not any(h in masked_lower for h in rule.fast_hints):
                continue
            matched_str = ""
            for chunk in _iter_windows(masked_line):
                m = rule.regex.search(chunk)
                if m:
                    matched_str = m.group(0).strip()
                    break
            if matched_str:
                findings.append(
                    SlopFinding(
                        pattern=rule.name,
                        line_number=line_num,
                        quote=_trim_quote(raw_line),
                        matched=matched_str,
                        fix=rule.fix,
                    )
                )
                if len(findings) >= max_findings:
                    break

    # Evaluate em-dash budget once across the whole input
    dash_limit = 0 if resolved_context == "short" else 2
    if len(em_dash_lines) > dash_limit and len(findings) < max_findings:
        first_line, first_quote, dash_char = em_dash_lines[dash_limit]
        findings.append(
            SlopFinding(
                pattern="em_dash_overuse",
                line_number=first_line,
                quote=first_quote,
                matched=f"{dash_char} ({len(em_dash_lines)} in {resolved_context} copy)",
                fix=(
                    "Use zero em/en dashes in short emails; use commas, periods, or plain hyphens."
                    if resolved_context == "short"
                    else f"Found {len(em_dash_lines)} em/en dashes (keep at most 2 in long docs; replace extras with commas or periods)."
                ),
            )
        )

    findings.sort(key=lambda f: (f.line_number, f.pattern))
    return findings[:max_findings]


def format_slop_report(findings: list[SlopFinding]) -> str:
    """Format findings in `no-ai-slop` Detect Mode (pattern + quoted line + short fix; never scores or rewrites)."""
    if not findings:
        return "No AI-slop patterns detected."
    lines = [f"Flagged {len(findings)} AI-slop pattern(s):"]
    for f in findings:
        lines.append(f'L{f.line_number} [{f.pattern}] "{f.quote}" -> Fix: {f.fix}')
    return "\n".join(lines)
