export interface ProseFinding {
  pattern: string;
  line_number: number;
  quote: string;
  matched: string;
  fix: string;
}

export interface LintReport {
  clean: boolean;
  issue_count: number;
  word_count: number;
  scan_ms: number;
  issues: ProseFinding[];
}

interface ClientRule {
  pattern: string;
  regex: RegExp;
  fix: string;
}

const CLIENT_RULES: ClientRule[] = [
  {
    pattern: "filler_cliche",
    regex:
      /\b(delve|foster|leverage|utilize|facilitate|empower|streamline|robust|cutting[- ]edge|paradigm|game[- ]changer|tapestry|realm|beacon|multifaceted|meticulous|intricate|paramount|transformative|elevate|embark|supercharge|harness|bespoke|synergy|thrilled|delighted|groundbreaking|revolutionary|passionate about|pick your brain|touching base|excited to reach out|just reaching out|writing to express|hope this (?:email |message |note )?finds you|hope all is well)\b/i,
    fix: "Cut the cliche and cite a concrete repo signal, benchmark, or technical mechanism.",
  },
  {
    pattern: "empty_phrase",
    regex:
      /\b(it(?:'s| is) worth noting|it(?:'s| is) important to note|at the end of the day|when it comes to|at its core|in today's world|in terms of|with regard to|in order to|going forward|furthermore|moreover)\b/i,
    fix: "Remove the throat-clearing phrase and lead directly with the engineering observation.",
  },
  {
    pattern: "binary_contrast",
    regex:
      /\b(?:(?:this|it|that)\s+(?:is\s+not|isn't)|(?:it's|that's)\s+not)\s+(?:just\s+)?[^.!?\n]{1,60}[.,;]\s*(?:it(?:'s|\s+is)|this\s+is|that(?:'s|\s+is))\b/i,
    fix: "State the concrete point directly without framing a contrast pair.",
  },
  {
    pattern: "colon_reveal",
    regex: /(?:^|[.!?]\s+)[Tt]he\s+(?:best\s+part|secret|catch|twist|trick|upshot|takeaway)\s*:\s+[a-z]/,
    fix: "Use a plain declarative sentence instead of a dramatic colon reveal.",
  },
  {
    pattern: "importance_puffery",
    regex:
      /\b(?:stands as a testament|marks a pivotal moment|plays a (?:vital|pivotal|crucial|key) role|cannot be overstated)\b/i,
    fix: "State the measurable fact and let the founder judge its weight.",
  },
];

export function runClientProseLint(
  text: string,
  context: "auto" | "short" | "document" = "auto"
): LintReport {
  const t0 = performance.now();
  const trimmed = text.trim();
  if (!trimmed) {
    return { clean: true, issue_count: 0, word_count: 0, scan_ms: 0.1, issues: [] };
  }

  const words = trimmed.split(/\s+/).length;
  const resolvedContext =
    context === "auto" ? (words > 200 || trimmed.startsWith("#") ? "document" : "short") : context;

  const issues: ProseFinding[] = [];
  let dashCount = 0;
  let firstDashLine = 1;
  let firstDashQuote = "";

  const lines = text.split(/\r?\n/);
  lines.forEach((rawLine, idx) => {
    const lineNum = idx + 1;
    const clean = rawLine.trim();
    if (!clean || clean.startsWith("```")) return;

    const masked = clean
      .replace(/`[^`\n]{1,240}`/g, " code ")
      .replace(/https?:\/\/[^\s,;)>\]]+/gi, " url ");

    if (masked.includes("\u2014") || /\s\u2013\s/.test(masked)) {
      dashCount += 1;
      if (dashCount === 1) {
        firstDashLine = lineNum;
        firstDashQuote = clean.slice(0, 140);
      }
    }

    for (const rule of CLIENT_RULES) {
      const m = rule.regex.exec(masked);
      if (m) {
        issues.push({
          pattern: rule.pattern,
          line_number: lineNum,
          quote: clean.slice(0, 140),
          matched: m[0],
          fix: rule.fix,
        });
      }
    }
  });

  const dashLimit = resolvedContext === "short" ? 0 : 2;
  if (dashCount > dashLimit) {
    issues.push({
      pattern: "em_dash_overuse",
      line_number: firstDashLine,
      quote: firstDashQuote,
      matched: "\u2014",
      fix:
        resolvedContext === "short"
          ? "Replace em dashes in short outreach notes with commas or periods."
          : "Keep at most 2 em dashes in long documents.",
    });
  }

  const scanMs = Math.max(0.1, Number((performance.now() - t0).toFixed(2)));
  return {
    clean: issues.length === 0,
    issue_count: issues.length,
    word_count: words,
    scan_ms: scanMs,
    issues,
  };
}
