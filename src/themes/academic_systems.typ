// Theme 3: academic_systems.typ — Classic Systems-Paper Technical Note
// Ideal for ML/Data Science, research-heavy AI startups, and `--mode oss-first-pr`.
// Security Contract: Reads ALL dynamic input strictly via `json(bytes(sys.inputs.payload))`.
// Zero string interpolation, zero `#eval()`, protocol-allowlisted `#link()`, Typst 0.15+ clean.

#let raw-payload = sys.inputs.at("payload", default: "{}")
#let data = json(bytes(raw-payload))

// ── Null-Safe & Type-Safe Field Extractors ─────────────────────────────────
#let str-val(dict, key, fallback: "") = {
  if type(dict) != dictionary { return fallback }
  let v = dict.at(key, default: fallback)
  if v == none { fallback } else if type(v) == str { v.trim() } else { str(v) }
}

#let arr-val(dict, key) = {
  if type(dict) != dictionary { return () }
  let v = dict.at(key, default: ())
  if type(v) == array { v } else { () }
}

#let is-http-url(url) = {
  if type(url) != str { return false }
  let u = url.trim()
  (u.starts-with("https://") or u.starts-with("http://")) and u.len() > 10 and not u.contains(" ")
}

#let safe-link(url, body) = {
  if is-http-url(url) {
    link(url.trim())[#body]
  } else {
    body
  }
}

#let parse-plan-item(it, idx) = {
  let default-phases = ("Phase I (Weeks 1–2)", "Phase II (Weeks 2–3)", "Phase III (Weeks 3–4)", "Phase IV (Week 4+)")
  let fallback-phase = default-phases.at(calc.min(idx, default-phases.len() - 1))
  if type(it) == dictionary {
    let ph = str-val(it, "phase", fallback: fallback-phase)
    let dt = str-val(it, "detail", fallback: str-val(it, "raw", fallback: ""))
    (phase: if ph != "" { ph } else { fallback-phase }, detail: dt)
  } else {
    let s = if it == none { "" } else { str(it).trim() }
    let parts = s.split(":")
    let p0 = lower(parts.at(0).trim())
    if parts.len() >= 2 and parts.at(0).len() <= 28 and (p0.starts-with("week") or p0.starts-with("phase") or p0.starts-with("day") or p0.starts-with("sprint")) {
      (phase: parts.at(0).trim(), detail: parts.slice(1).join(":").trim())
    } else {
      (phase: fallback-phase, detail: s)
    }
  }
}

#let parse-link-item(it) = {
  if type(it) == dictionary {
    let url = str-val(it, "url")
    let disp = str-val(it, "display", fallback: str-val(it, "label", fallback: url))
    (url: url, display: disp)
  } else {
    let s = if it == none { "" } else { str(it).trim() }
    (url: s, display: s)
  }
}

#let parse-system-item(it) = {
  if type(it) == dictionary {
    (
      name: str-val(it, "name", fallback: "System"),
      url: str-val(it, "url"),
      domains: arr-val(it, "domains"),
      summary: str-val(it, "summary"),
    )
  } else {
    (name: "System", url: "", domains: (), summary: if it == none { "" } else { str(it).trim() })
  }
}

// ── Systems-Paper Palette & Bundled Fonts ──────────────────────────────────
#let c-ink = rgb("#09090B")
#let c-body = rgb("#18181B")
#let c-muted = rgb("#52525B")
#let c-rule = rgb("#D4D4D8")
#let c-paper-box = rgb("#FAFAFA")
#let c-cobalt = rgb("#1D4ED8")
#let c-emerald = rgb("#065F46")

#let font-serif = ("Libertinus Serif", "New Computer Modern")
#let font-sans = ("Helvetica Neue", "Arial", "Libertinus Serif")
#let font-mono = ("DejaVu Sans Mono",)

// ── Unpack Payload Fields ──────────────────────────────────────────────────
#let mode = str-val(data, "mode", fallback: "internship")
#let company-name = str-val(data, "company_name", fallback: "Target Organization")
#let domain = str-val(data, "domain", fallback: "")
#let company-url = str-val(data, "company_url", fallback: "")
#let founder-name = str-val(data, "founder_name", fallback: company-name + " Maintainers & Engineering")
#let role-track = str-val(data, "target_role_track", fallback: "Systems & ML Engineering")
#let github-owner = str-val(data, "github_owner", fallback: "")
#let github-url = str-val(data, "github_url", fallback: "")
#let date-str = str-val(data, "date_str", fallback: "2026")

#let doc-title = str-val(data, "doc_title", fallback: company-name + ": Architectural Analysis & Contribution Proposal")
#let doc-subtitle = str-val(data, "doc_subtitle", fallback: role-track)

#let author-name = str-val(data, "author_name", fallback: "Engineering Contributor")
#let author-email = str-val(data, "author_email", fallback: "")
#let author-headline = str-val(data, "author_headline", fallback: "")
#let author-stack = str-val(data, "author_stack", fallback: "")
#let author-links = arr-val(data, "author_links")

#let company-stand = str-val(data, "company_stand", fallback: "This technical note examines the target system's architecture, live repository signals, and concrete engineering contribution opportunities.")
#let signals = arr-val(data, "realtime_signals")
#let stack-items = arr-val(data, "stack_and_architecture")
#let bottlenecks = arr-val(data, "flaws_and_gaps")
#let plan-items = arr-val(data, "contribution_plan")
#let questions = arr-val(data, "call_questions")
#let systems = arr-val(data, "shipped_systems")
#let metrics = arr-val(data, "proof_metrics")
#let pr-url = str-val(data, "pr_url")
#let ai-disclosure = str-val(data, "ai_disclosure")
#let human-note = str-val(data, "human_note")

// ── Page & Typography Setup ────────────────────────────────────────────────
#set document(title: doc-title, author: author-name)
#set page(
  paper: "us-letter",
  margin: (x: 0.74in, top: 0.64in, bottom: 0.64in),
  header: context {
    if counter(page).get().first() > 1 [
      #grid(
        columns: (1fr, auto),
        text(font: font-sans, size: 7.5pt, fill: c-muted)[#company-name — Systems Architecture & Contribution Note],
        text(font: font-mono, size: 7.5pt, fill: c-muted)[#author-name],
      )
      #v(2pt)
      #line(length: 100%, stroke: 0.4pt + c-rule)
    ]
  },
  footer: context {
    align(center)[
      #text(font: font-serif, size: 8.5pt, fill: c-muted)[
        — #counter(page).display("1 of 1", both: true) —
      ]
    ]
  },
)

#set text(
  font: font-serif,
  size: 9.8pt,
  fill: c-body,
  number-type: "lining",
  number-width: "tabular",
  fallback: true,
)
#set par(leading: 0.58em, spacing: 0.72em, justify: true)
#show heading: set block(sticky: true)

#let paper-section(sec-num, title) = {
  v(7pt, weak: true)
  block(sticky: true, above: 9pt, below: 4.5pt)[
    #text(font: font-sans, size: 10.4pt, weight: "bold", fill: c-ink)[
      §#sec-num #h(4pt) #title
    ]
  ]
}

// ── Classic Systems-Paper Title Block ──────────────────────────────────────
#let clean-links = author-links.map(parse-link-item).filter(it => it.display != "")
#line(length: 100%, stroke: 1.2pt + c-ink)
#v(7pt)
#align(center)[
  #text(font: font-serif, size: 15.2pt, weight: "bold", fill: c-ink)[#doc-title]
  #if doc-subtitle != "" [
    #v(2.5pt)
    #text(font: font-serif, style: "italic", size: 10.2pt, fill: c-muted)[#doc-subtitle]
  ]
  #v(6pt)
  #text(font: font-sans, size: 9.2pt, weight: "bold", fill: c-ink)[#author-name]
  #if author-email != "" [
    #h(4pt) #text(font: font-mono, size: 7.8pt, fill: c-muted)[\<#author-email\>]
  ]
  #if author-headline != "" [
    #linebreak()
    #text(font: font-serif, size: 8.9pt, fill: c-muted)[#author-headline]
  ]
  #if clean-links.len() > 0 or domain != "" or github-owner != "" [
    #linebreak()
    #text(font: font-mono, size: 7.5pt, fill: c-muted)[
      #if domain != "" [Target: #safe-link(company-url, text(fill: if is-http-url(company-url) { c-cobalt } else { c-muted })[#domain])]
      #if github-owner != "" [#if domain != "" [ · ]Repo: #safe-link(github-url, text(fill: if is-http-url(github-url) { c-cobalt } else { c-muted })[github.com/#github-owner])]
      #for (i, lnk) in clean-links.enumerate() [
        #if domain != "" or github-owner != "" or i > 0 [ · ]
        #safe-link(lnk.url, text(fill: if is-http-url(lnk.url) { c-cobalt } else { c-muted })[#lnk.display])
      ]
    ]
  ]
  #v(3pt)
  #text(font: font-sans, size: 8pt, fill: c-muted)[
    Prepared for #strong[#founder-name] (#company-name) · Mode: #upper(mode) · #date-str
  ]
]
#v(6pt)
#line(length: 100%, stroke: 0.5pt + c-ink)

// ── Indented Scholarly Abstract & PR Provenance ────────────────────────────
#v(6pt)
#pad(x: 16pt)[
  #block(
    width: 100%,
    fill: c-paper-box,
    stroke: 0.5pt + c-rule,
    inset: (x: 10pt, y: 7pt),
  )[
    #set par(justify: true, leading: 0.54em)
    #text(font: font-sans, size: 8.2pt, weight: "bold", fill: c-ink)[ABSTRACT — ]
    #text(size: 9.3pt)[#company-stand]
    #if human-note != "" [
      #v(3pt)
      #text(font: font-sans, size: 8pt, weight: "bold", fill: c-emerald)[Empirical Note: ]
      #text(size: 9pt, style: "italic")[#human-note]
    ]
    #if pr-url != "" [
      #v(3pt)
      #text(font: font-sans, size: 8pt, weight: "bold", fill: c-cobalt)[Submitted Pull Request Anchor: ]
      #safe-link(pr-url, text(font: font-mono, size: 7.8pt, fill: c-cobalt)[#pr-url])
    ]
  ]
]

// ── §1. Live Repository & Product Telemetry ────────────────────────────────
#if signals.len() > 0 [
  #paper-section("1", "Observed Repository & Product Signals")
  #for (idx, sig) in signals.enumerate() [
    #let s = if sig == none { "" } else { str(sig).trim() }
    #if s != "" [
      #block(spacing: 4pt)[
        #grid(
          columns: (18pt, 1fr),
          text(font: font-mono, size: 7.6pt, fill: c-muted)[\[#(idx + 1)\]],
          text(size: 9.5pt)[#s],
        )
      ]
    ]
  ]
]

// ── §2. System Stack & Runtime Surface ─────────────────────────────────────
#if stack-items.len() > 0 or author-stack != "" [
  #paper-section("2", "System Architecture & Runtime Surface")
  #if stack-items.len() > 0 [
    #for st in stack-items [
      #let s = if st == none { "" } else { str(st).trim() }
      #if s != "" [
        #block(spacing: 4pt)[
          #grid(
            columns: (12pt, 1fr),
            text(font: font-serif, weight: "bold")[•],
            text(size: 9.5pt)[#s],
          )
        ]
      ]
    ]
  ] else [
    #text(size: 9.5pt)[Primary engineering stack: #author-stack.]
  ]
]

// ── §3. Bottleneck Hypotheses & Failure Modes ──────────────────────────────
#if bottlenecks.len() > 0 [
  #paper-section("3", "Bottleneck Hypotheses & Edge-Case Analysis")
  #for (idx, item) in bottlenecks.enumerate() [
    #let b = if item == none { "" } else { str(item).trim() }
    #if b != "" [
      #block(spacing: 5pt)[
        #text(font: font-sans, size: 8.4pt, weight: "bold", fill: c-ink)[Hypothesis H#(idx + 1). ]
        #text(size: 9.5pt)[#b]
      ]
    ]
  ]
]

// ── §4. Booktabs Execution Schedule ────────────────────────────────────────
#if plan-items.len() > 0 [
  #paper-section("4", "Proposed Implementation & Verification Schedule")
  #table(
    columns: (88pt, 1fr),
    stroke: (x, y) => (
      top: if y == 0 { 1pt + c-ink } else if y == 1 { 0.5pt + c-ink } else { 0pt },
      bottom: 0.4pt + c-rule,
      left: 0pt,
      right: 0pt,
    ),
    inset: (x: 6pt, y: 5pt),
    align: (left + top, left + top),
    table.header(
      text(font: font-sans, size: 8pt, weight: "bold", fill: c-ink)[Milestone],
      text(font: font-sans, size: 8pt, weight: "bold", fill: c-ink)[Technical Deliverable & Verification Scope],
    ),
    ..for (idx, raw-it) in plan-items.enumerate() {
      let p = parse-plan-item(raw-it, idx)
      if p.detail != "" {
        (
          text(font: font-mono, size: 7.6pt, weight: "bold", fill: c-emerald)[#p.phase],
          text(size: 9.3pt)[#p.detail],
        )
      } else { () }
    }
  )
]

// ── §5. Prior Shipped Systems & Empirical Track Record ─────────────────────
#if systems.len() > 0 or metrics.len() > 0 [
  #paper-section("5", "Prior Shipped Systems & Empirical Provenance")
  #if metrics.len() > 0 [
    #block(spacing: 5pt)[
      #text(font: font-sans, size: 8.2pt, weight: "bold", fill: c-emerald)[Verified Track Record: ]
      #for (i, m) in metrics.enumerate() [
        #let ms = if m == none { "" } else { str(m).trim() }
        #if ms != "" [
          #if i > 0 [ · ]
          #text(font: font-mono, size: 7.8pt, fill: c-ink)[#ms]
        ]
      ]
    ]
  ]
  #for raw-sys in systems [
    #let sys-it = parse-system-item(raw-sys)
    #block(spacing: 4.5pt)[
      #strong[#sys-it.name]
      #if sys-it.url != "" [
        #h(3pt) (#safe-link(sys-it.url, text(font: font-mono, size: 7.6pt, fill: c-cobalt)[#sys-it.url]))
      ]
      #if sys-it.summary != "" [: #text(size: 9.4pt)[#sys-it.summary]]
    ]
  ]
]

// ── §6. Open Technical Questions ───────────────────────────────────────────
#if questions.len() > 0 [
  #paper-section("6", "Open Questions for Maintainer / Founder Review")
  #for (idx, q) in questions.enumerate() [
    #let qs = if q == none { "" } else { str(q).trim() }
    #if qs != "" [
      #block(spacing: 4pt)[
        #grid(
          columns: (18pt, 1fr),
          text(font: font-sans, size: 8.4pt, weight: "bold", fill: c-ink)[#(idx + 1).],
          text(size: 9.4pt)[#qs],
        )
      ]
    ]
  ]
]

#if ai-disclosure != "" [
  #v(7pt)
  #line(length: 35%, stroke: 0.5pt + c-rule)
  #v(3pt)
  #text(font: font-sans, size: 7.6pt, style: "italic", fill: c-muted)[#ai-disclosure]
]
