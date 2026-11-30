export interface DraftLintIssue {
  id: string;
  pattern: string;
  label: string;
  lineNumber: number;
  matched: string;
  quote: string;
  fix: string;
}

export interface HighlightSegment {
  text: string;
  kind: "plain" | "flagged" | "proof";
}

export interface DraftLintResult {
  clean: boolean;
  wordCount: number;
  wordBudgetState: "empty" | "short" | "optimal" | "long";
  scanMs: number;
  issues: DraftLintIssue[];
  proofAnchors: string[];
  readinessPct: number;
  segments: HighlightSegment[];
}

interface PatternSpec {
  pattern: string;
  label: string;
  regex: RegExp;
  fix: string;
}

const INLINE_CODE_RE = /`[^`\n]{1,240}`/g;
const URL_RE =
  /https?:\/\/[^\s,;)>\]]+|(?<![a-z0-9.-])(?:[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?\.){1,3}(?:com|io|dev|ai|xyz|so|app|co|org|net|sh|me|edu|in|uk|tech|cloud|gg)\b(?:\/[A-Za-z0-9_./~%+-]{1,120})?/gi;

const PROSE_RULES: PatternSpec[] = [
  {
    pattern: "throat_clearing",
    label: "Throat-clearing opener",
    regex:
      /\b(?:(?:i )?hope this (?:email |message |note )?finds you(?: well)?|hope you(?:'re| are) doing well|hope all is well|here(?:'s| is) the thing|here(?:'s| is) what i mean|let me be clear|i(?:'ll| will) be honest|just reaching out|touching base|excited to reach out|writing to express)\b/i,
    fix: "Cut the greeting cliche and open with the exact issue, PR, or benchmark you ran.",
  },
  {
    pattern: "empty_praise",
    label: "Empty praise",
    regex:
      /\b(?:love what you(?:'re| are) building|huge fan|deeply admire|huge admirer|blown away|impressed by|loved reading|i love how|passionate about)\b/i,
    fix: "Replace generic praise with a concrete repository bottleneck or workload you tested.",
  },
  {
    pattern: "hype_buzzwords",
    label: "Hype buzzword",
    regex:
      /\b(?:delve(?:s|d|ing)?|foster(?:s|ed|ing)?|leverage(?:s|d|ing)?|utilize(?:s|d|ing)?|facilitate(?:s|d|ing)?|empower(?:s|ed|ing)?|streamline(?:s|d|ing)?|robust|cutting[- ]edge|paradigm(?:\s+shift)?|game[- ]changer|synerg(?:y|ies|ize)|revolution(?:ary|izing|ize)|supercharge(?:s|d|ing)?|transformative|elevate(?:s|d|ing)?|embark(?:s|ed|ing)?|harness(?:es|ed|ing)?|ever[- ]evolving|bespoke|seamless(?:ly)?|thrilled|delighted|groundbreaking|world[- ]class|best[- ]in[- ]class|next[- ]gen(?:eration)?)\b/i,
    fix: "Drop inflated buzzwords and cite a measurable latency, memory, or throughput change.",
  },
  {
    pattern: "binary_contrast",
    label: "Binary 'not X, it's Y'",
    regex:
      /\b(?:(?:(?:this|it|that)\s+(?:is\s+not|isn't)|(?:it's|that's)\s+not)\s+(?:just\s+)?[^.!?\n]{1,60}[.,;]\s*(?:it(?:'s|\s+is)|this\s+is|that(?:'s|\s+is))|the\s+(?:question|problem|issue|goal|point)\s+(?:is\s+not|isn't)\s+[^.!?\n]{1,60}[.,;]\s*it(?:'s|\s+is)|not\s+about\s+[^.!?\n]{1,45}[,;.]\s*it(?:'s|\s+is)\s+about)\b/i,
    fix: "State what you built directly instead of framing a 'not X, it's Y' contrast.",
  },
  {
    pattern: "filler_phrase",
    label: "Filler padding",
    regex:
      /\b(?:it(?:'s| is) worth noting|it(?:'s| is) important to note|at the end of the day|when it comes to|at its core|in today's world|in order to|going forward|fundamentally|crucially|importantly|inherently|inevitably|serves as (?:a|an|the)|(?:stands|serves) as a testament|marks a pivotal moment)\b/i,
    fix: "Remove filler padding and lead directly with the subject and verb.",
  },
  {
    pattern: "vague_ask",
    label: "Unscoped ask",
    regex:
      /\b(?:pick your brain|coffee chat|jam on|any open roles|tell me more about your roadmap)\b/i,
    fix: "Ask for a scoped 15-minute call tied to a specific role, PR, or 1-page architecture note.",
  },
];

const PROOF_TOKEN_RE =
  /(?:https?:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(?:\/(?:issues|pull)\/\d+)?|\b[A-Za-z0-9_.-]+#\d+\b|#\d+\b|\b(?:issue|pr|pull)\s+#?\d+\b|\b\d+(?:\.\d+)?\s*(?:ms|us|ns|s|kb|mb|gb|%|x|rps|qps)\b|\bp(?:50|95|99)\b|\b\d+\s+(?:batches|pages|tabs|workers|queries)\b|\b(?:1-page|typst|flamegraph|prototype|benchmark|reproduced)\b)/gi;

function maskCodeAndUrls(line: string): string {
  const normalized = line.replace(/[\u2018\u2019]/g, "'");
  const withoutCode = normalized.includes("`")
    ? normalized.replace(INLINE_CODE_RE, (m) => " ".repeat(m.length))
    : normalized;
  return withoutCode.replace(URL_RE, (m) => " ".repeat(m.length));
}

function trimQuote(line: string, limit = 132): string {
  const clean = line.trim();
  return clean.length <= limit ? clean : `${clean.slice(0, limit - 3)}...`;
}

function buildHighlightSegments(
  body: string,
  flaggedMatches: string[],
  proofMatches: string[]
): HighlightSegment[] {
  if (!body) return [];

  interface Span {
    start: number;
    end: number;
    kind: "flagged" | "proof";
  }

  const spans: Span[] = [];
  const lowerBody = body.toLowerCase().replace(/[\u2018\u2019]/g, "'");

  const addPhraseSpans = (phrases: string[], kind: "flagged" | "proof") => {
    for (const raw of phrases) {
      const needle = raw.trim().toLowerCase().replace(/[\u2018\u2019]/g, "'");
      if (!needle || needle.length < 2) continue;
      let fromIdx = 0;
      while (fromIdx < lowerBody.length) {
        const hit = lowerBody.indexOf(needle, fromIdx);
        if (hit === -1) break;
        spans.push({ start: hit, end: hit + needle.length, kind });
        fromIdx = hit + needle.length;
      }
    }
  };

  addPhraseSpans(flaggedMatches, "flagged");
  addPhraseSpans(proofMatches, "proof");

  if (spans.length === 0) {
    return [{ text: body, kind: "plain" }];
  }

  spans.sort((a, b) => {
    if (a.start !== b.start) return a.start - b.start;
    if (a.kind !== b.kind) return a.kind === "flagged" ? -1 : 1;
    return b.end - a.end;
  });

  const merged: Span[] = [];
  for (const sp of spans) {
    const prev = merged[merged.length - 1];
    if (!prev || sp.start >= prev.end) {
      merged.push(sp);
    }
  }

  const out: HighlightSegment[] = [];
  let cursor = 0;
  for (const sp of merged) {
    if (sp.start > cursor) {
      out.push({ text: body.slice(cursor, sp.start), kind: "plain" });
    }
    out.push({ text: body.slice(sp.start, sp.end), kind: sp.kind });
    cursor = sp.end;
  }
  if (cursor < body.length) {
    out.push({ text: body.slice(cursor), kind: "plain" });
  }
  return out;
}

export function lintColdEmailDraft(subject: string, body: string): DraftLintResult {
  const t0 = typeof performance !== "undefined" ? performance.now() : 0;

  const cleanBody = body.slice(0, 12000);
  const cleanSubject = subject.slice(0, 400);
  const combined = cleanSubject.trim() ? `Subject: ${cleanSubject}\n${cleanBody}` : cleanBody;

  const bodyWords = cleanBody.trim() ? cleanBody.trim().split(/\s+/).length : 0;

  let wordBudgetState: DraftLintResult["wordBudgetState"] = "optimal";
  if (bodyWords === 0) {
    wordBudgetState = "empty";
  } else if (bodyWords < 45) {
    wordBudgetState = "short";
  } else if (bodyWords > 90) {
    wordBudgetState = "long";
  }

  const issues: DraftLintIssue[] = [];
  const flaggedTokens: string[] = [];
  let emDashCount = 0;
  let firstDashLine = 1;
  let firstDashQuote = "";

  const lines = combined.split(/\r?\n/);
  const hasSubjectLine = Boolean(cleanSubject.trim());

  for (let i = 0; i < lines.length; i++) {
    const rawLine = lines[i];
    if (!rawLine.trim()) continue;
    const displayLineNum = hasSubjectLine ? (i === 0 ? 0 : i) : i + 1;
    const lineForInspect = i === 0 && hasSubjectLine ? cleanSubject : rawLine;
    const masked = maskCodeAndUrls(lineForInspect).slice(0, 4096);

    const dashMatches = masked.match(/\u2014|\s\u2013\s/g);
    if (dashMatches) {
      if (emDashCount === 0) {
        firstDashLine = Math.max(1, displayLineNum);
        firstDashQuote = trimQuote(lineForInspect);
      }
      emDashCount += dashMatches.length;
    }

    for (const rule of PROSE_RULES) {
      const m = rule.regex.exec(masked);
      if (m && m[0]) {
        const matched = m[0].trim();
        flaggedTokens.push(matched);
        issues.push({
          id: `${rule.pattern}-${i}`,
          pattern: rule.pattern,
          label: rule.label,
          lineNumber: displayLineNum,
          matched,
          quote: trimQuote(lineForInspect),
          fix: rule.fix,
        });
      }
    }
  }

  if (emDashCount >= 1) {
    flaggedTokens.push("\u2014");
    issues.push({
      id: "em_dash_overuse",
      pattern: "em_dash_overuse",
      label: emDashCount >= 2 ? `Em-dash cluster (${emDashCount})` : "Em dash in short copy",
      lineNumber: firstDashLine,
      matched: `\u2014 (${emDashCount} found)`,
      quote: firstDashQuote,
      fix: "Use zero em dashes in short founder emails; replace with periods or plain commas.",
    });
  }

  // Extract concrete proof anchors across Subject + Body
  const proofSet = new Set<string>();
  const rawScanWindow = `${cleanSubject}\n${cleanBody}`.slice(0, 8192);
  let pm: RegExpExecArray | null;
  PROOF_TOKEN_RE.lastIndex = 0;
  while ((pm = PROOF_TOKEN_RE.exec(rawScanWindow)) !== null) {
    const token = pm[0].trim();
    if (token && proofSet.size < 8) {
      proofSet.add(token);
    }
  }
  const proofAnchors = Array.from(proofSet);

  if (bodyWords > 90) {
    issues.push({
      id: "word_budget_long",
      pattern: "word_budget",
      label: `Over 90w budget (${bodyWords}w)`,
      lineNumber: 1,
      matched: `${bodyWords} words`,
      quote: "Founder cold emails perform best between 45 and 90 words.",
      fix: `Trim ${bodyWords - 90} words of setup so your proof and 15-minute ask fit on one screen.`,
    });
  } else if (bodyWords > 0 && bodyWords < 35) {
    issues.push({
      id: "word_budget_short",
      pattern: "word_budget",
      label: `Under 45w budget (${bodyWords}w)`,
      lineNumber: 1,
      matched: `${bodyWords} words`,
      quote: "Add one specific engineering observation and one concrete ask.",
      fix: "Aim for 45 to 90 words naming an issue, benchmark number, and clear next step.",
    });
  }

  if (bodyWords >= 12 && proofAnchors.length === 0) {
    issues.push({
      id: "missing_proof",
      pattern: "missing_proof",
      label: "Zero proof anchors",
      lineNumber: 1,
      matched: "0 repo / metric citations",
      quote: "No #issue number, PR link, or measurable benchmark found.",
      fix: "Cite at least one concrete proof anchor (#issue number, latency/RSS delta, or repo URL).",
    });
  }

  const segments = buildHighlightSegments(cleanBody, flaggedTokens, proofAnchors);

  let readiness = 100;
  if (bodyWords === 0) {
    readiness = 0;
  } else {
    readiness -= Math.min(72, issues.length * 16);
    if (proofAnchors.length >= 2) readiness += 8;
    if (wordBudgetState === "optimal") readiness += 6;
    readiness = Math.max(8, Math.min(100, readiness));
    if (issues.length === 0 && proofAnchors.length >= 1 && wordBudgetState === "optimal") {
      readiness = 100;
    }
  }

  const elapsed =
    typeof performance !== "undefined"
      ? Math.max(0.1, Number((performance.now() - t0).toFixed(2)))
      : 0.2;

  return {
    clean: bodyWords > 0 && issues.length === 0,
    wordCount: bodyWords,
    wordBudgetState,
    scanMs: elapsed,
    issues,
    proofAnchors,
    readinessPct: readiness,
    segments,
  };
}
