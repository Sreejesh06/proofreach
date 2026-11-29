// Theme 1: stripe_rfc.typ - Engineering RFC Layout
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
  let default-phases = ("Week 1–2", "Week 2–3", "Week 3–4", "Week 4+")
  let fallback-phase = default-phases.at(calc.min(idx, default-phases.len() - 1))
  if type(it) == dictionary {
    let ph = str-val(it, "phase", fallback: fallback-phase)
    let dt = str-val(it, "detail", fallback: str-val(it, "raw", fallback: ""))
    (phase: if ph != "" { ph } else { fallback-phase }, detail: dt)
  } else {
    let s = if it == none { "" } else { str(it).trim() }
    let parts = s.split(":")
    let p0 = lower(parts.at(0).trim())
    if parts.len() >= 2 and parts.at(0).len() <= 28 and (p0.starts-with("week") or p0.starts-with("phase") or p0.starts-with("day") or p0.starts-with("stage")) {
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
      name: str-val(it, "name", fallback: "Shipped System"),
      url: str-val(it, "url"),
      domains: arr-val(it, "domains"),
      summary: str-val(it, "summary"),
    )
  } else {
    (name: "Project", url: "", domains: (), summary: if it == none { "" } else { str(it).trim() })
  }
}

// ── Design Tokens (Warm Umber + Slate-Indigo + Warm Terracotta) ────────────
#let c-ink = rgb("#231E1C")
#let c-body = rgb("#332D2A")
#let c-muted = rgb("#6E655F")
#let c-surface = rgb("#FAF7F2")
#let c-subtle = rgb("#F4EFE8")
#let c-border = rgb("#E5DDD3")
#let c-cobalt = rgb("#3B527E")
#let c-cobalt-dark = rgb("#2B3D60")
#let c-cobalt-bg = rgb("#F2F5FA")
#let c-cobalt-bd = rgb("#CDD7E8")
#let c-terracotta = rgb("#C85A32")
#let c-terracotta-dark = rgb("#9E4220")
#let c-terracotta-bg = rgb("#FDF2EC")
#let c-terracotta-bd = rgb("#F0C9B6")
#let c-amber-dark = rgb("#8A4E14")
#let c-amber-bg = rgb("#FDF6EC")
#let c-amber-bd = rgb("#F1D7AD")

#let font-sans = ("Helvetica Neue", "Arial", "Libertinus Serif")
#let font-mono = ("DejaVu Sans Mono",)

// ── Unpack Payload Fields ──────────────────────────────────────────────────
#let mode = str-val(data, "mode", fallback: "internship")
#let company-name = str-val(data, "company_name", fallback: "Target Startup")
#let domain = str-val(data, "domain", fallback: "")
#let company-url = str-val(data, "company_url", fallback: "")
#let founder-name = str-val(data, "founder_name", fallback: company-name + " Engineering")
#let role-track = str-val(data, "target_role_track", fallback: "Software Engineering")
#let open-role = str-val(data, "open_role", fallback: "")
#let open-role-url = str-val(data, "open_role_url", fallback: "")
#let company-size = str-val(data, "company_size", fallback: "")
#let github-owner = str-val(data, "github_owner", fallback: "")
#let github-url = str-val(data, "github_url", fallback: "")
#let date-str = str-val(data, "date_str", fallback: "2026")

#let doc-title = str-val(data, "doc_title", fallback: company-name + " - Engineering Note")
#let doc-subtitle = str-val(data, "doc_subtitle", fallback: role-track)

#let author-name = str-val(data, "author_name", fallback: "Engineering Candidate")
#let author-email = str-val(data, "author_email", fallback: "")
#let author-headline = str-val(data, "author_headline", fallback: "")
#let author-stack = str-val(data, "author_stack", fallback: "")
#let author-links = arr-val(data, "author_links")

#let company-stand = str-val(data, "company_stand", fallback: "Notes from public product docs, changelogs, and repositories.")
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
#let clean-links = author-links.map(parse-link-item).filter(it => it.display != "")
#set document(title: doc-title, author: author-name)
#set page(
  paper: "us-letter",
  margin: (x: 0.56in, top: 0.48in, bottom: 0.50in),
  footer: context {
    line(length: 100%, stroke: 0.5pt + c-border)
    v(2.5pt)
    grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      text(font: font-mono, size: 7pt, fill: c-muted)[
        ENGINEERING NOTE · #company-name #if domain != "" and lower(company-name) != lower(domain) [· #domain] · #author-name
      ],
      text(font: font-mono, size: 7pt, fill: c-muted)[
        Page #counter(page).display("1 / 1", both: true)
      ],
    )
  },
)

#set text(
  font: font-sans,
  size: 9pt,
  fill: c-body,
  number-type: "lining",
  number-width: "tabular",
  fallback: true,
)
#set par(leading: 0.52em, spacing: 0.62em, justify: false)
#show heading: set block(sticky: true)

// ── Reusable UI Primitives ─────────────────────────────────────────────────
#let pill(label, bg: c-subtle, fg: c-ink, bd: c-border) = box(
  fill: bg,
  stroke: 0.5pt + bd,
  radius: 3pt,
  inset: (x: 5pt, y: 1.8pt),
  baseline: 15%,
  text(font: font-mono, size: 7pt, weight: "bold", fill: fg)[#label],
)

#let rfc-section(num, title) = {
  v(4.5pt, weak: true)
  block(sticky: true, width: 100%, above: 6.5pt, below: 4pt)[
    #grid(
      columns: (auto, 1fr),
      column-gutter: 6.5pt,
      align: (left + horizon, left + horizon),
      box(
        fill: c-cobalt-bg,
        stroke: 0.5pt + c-cobalt-bd,
        radius: 2.5pt,
        inset: (x: 4.5pt, y: 1.4pt),
        text(font: font-mono, size: 7pt, weight: "bold", fill: c-cobalt-dark)[#num],
      ),
      text(size: 10.1pt, weight: "bold", fill: c-ink, tracking: -0.1pt)[#title],
    )
    #v(2pt)
    #line(length: 100%, stroke: 0.5pt + c-border)
  ]
}

// ── Top RFC Masthead ───────────────────────────────────────────────────────
#grid(
  columns: (1fr, auto),
  align: (left + horizon, right + horizon),
  text(font: font-mono, size: 7.3pt, weight: "bold", fill: c-cobalt, tracking: 0.5pt)[
    ENGINEERING NOTE
  ],
  pill(upper(mode), bg: c-cobalt-bg, fg: c-cobalt-dark, bd: c-cobalt-bd),
)
#v(2.5pt)
#text(size: 15pt, weight: "bold", fill: c-ink, tracking: -0.25pt)[#doc-title]
#if doc-subtitle != "" [
  #v(1pt)
  #text(size: 9.3pt, weight: "medium", fill: c-muted)[#doc-subtitle]
]
#v(5pt)

// ── Metadata Grid ──────────────────────────────────────────────────────────
#table(
  columns: (70pt, 1fr, 72pt, 1fr),
  stroke: 0.5pt + c-border,
  inset: (x: 6.5pt, y: 4pt),
  fill: (col, row) => if col == 0 or col == 2 { c-surface } else { white },
  text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-muted)[COMPANY],
  [
    #strong(text(fill: c-ink)[#company-name])
    #if domain != "" [ · #safe-link(company-url, text(font: font-mono, size: 7.5pt, fill: if is-http-url(company-url) { c-cobalt-dark } else { c-muted })[#domain])]
    #if company-size != "" [ · #text(size: 8pt, fill: c-muted)[#company-size]]
  ],
  text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-muted)[FOR],
  [#text(weight: "medium", fill: c-ink)[#founder-name]],

  text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-muted)[FROM],
  [
    #strong(text(fill: c-ink)[#author-name])
    #if author-email != "" [ · #text(font: font-mono, size: 7.4pt, fill: c-muted)[#author-email]]
  ],
  text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-muted)[ROLE / DATE],
  [
    #if open-role != "" [#safe-link(open-role-url, text(weight: "medium", fill: if is-http-url(open-role-url) { c-cobalt-dark } else { c-ink })[#open-role])] else [#text(weight: "medium", fill: c-ink)[#role-track]]
    #text(fill: c-muted)[ · #date-str]
  ],
  ..(if author-headline != "" or clean-links.len() > 0 or github-owner != "" {
    (
      text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-muted)[LINKS],
      table.cell(colspan: 3)[
        #if author-headline != "" [#text(size: 8.3pt, fill: c-body)[#author-headline]]
        #for (i, lnk) in clean-links.enumerate() [
          #if author-headline != "" or i > 0 [ · ]
          #safe-link(lnk.url, text(font: font-mono, size: 7.4pt, fill: if is-http-url(lnk.url) { c-cobalt-dark } else { c-muted })[#lnk.display])
        ]
        #if github-owner != "" [
          #if author-headline != "" or clean-links.len() > 0 [ · ]
          GitHub: #safe-link(github-url, text(font: font-mono, size: 7.4pt, fill: if is-http-url(github-url) { c-cobalt-dark } else { c-muted })[github.com/#github-owner])
        ]
      ],
    )
  } else { () }),
)

// ── Left-Bordered Cobalt Summary Callout ───────────────────────────────────
#v(4pt)
#block(
  width: 100%,
  fill: c-cobalt-bg,
  stroke: (left: 2.5pt + c-cobalt, top: 0.5pt + c-cobalt-bd, right: 0.5pt + c-cobalt-bd, bottom: 0.5pt + c-cobalt-bd),
  radius: (right: 4pt),
  inset: (x: 9pt, y: 5.5pt),
)[
  #let first-plan = if plan-items.len() > 0 {
    parse-plan-item(plan-items.at(0), 0)
  } else {
    (phase: "Week 1–2", detail: "Ship scoped fixes and tests across priority product workflows.")
  }
  #text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-cobalt-dark)[SUMMARY]
  #h(5pt)
  #pill(first-plan.phase, bg: c-terracotta-bg, fg: c-terracotta-dark, bd: c-terracotta-bd)
  #if pr-url != "" [
    #h(4pt)
    #safe-link(pr-url, pill("PR LINKED", bg: white, fg: c-cobalt-dark, bd: c-cobalt-bd))
  ]
  #v(2.5pt)
  #text(size: 8.8pt, fill: c-ink)[#first-plan.detail]
  #if human-note != "" [
    #v(2pt)
    #text(size: 8.3pt, fill: c-cobalt-dark)[#strong[Note from testing:] #human-note]
  ]
]

// ── 01. Context & Live Signals ─────────────────────────────────────────────
#rfc-section("01", "Open Gaps & Live Signals")
#text(fill: c-body)[#company-stand]

#if signals.len() > 0 [
  #v(3pt)
  #for sig in signals [
    #let s = if sig == none { "" } else { str(sig).trim() }
    #if s != "" [
      #block(spacing: 4pt)[
        #grid(
          columns: (10pt, 1fr),
          text(font: font-mono, size: 8pt, weight: "bold", fill: c-cobalt)[›],
          text(size: 9pt)[#s],
        )
      ]
    ]
  ]
]

// ── 02. Stack & Architecture ───────────────────────────────────────────────
#if stack-items.len() > 0 or author-stack != "" [
  #rfc-section("02", "Stack & Architecture")
  #if stack-items.len() > 0 [
    #for st in stack-items [
      #let s = if st == none { "" } else { str(st).trim() }
      #if s != "" [
        #block(spacing: 4pt)[
          #grid(
            columns: (10pt, 1fr),
            text(font: font-mono, size: 8pt, weight: "bold", fill: c-muted)[•],
            text(size: 9pt)[#s],
          )
        ]
      ]
    ]
  ] else [
    #text(size: 9pt)[Stack overlap: #author-stack]
  ]
]

// ── 03. Edge Cases & Failure Modes ─────────────────────────────────────────
#if bottlenecks.len() > 0 [
  #rfc-section("03", "Edge Cases & Concrete Issues")
  #for (idx, item) in bottlenecks.enumerate() [
    #let b = if item == none { "" } else { str(item).trim() }
    #if b != "" [
      #block(
        width: 100%,
        fill: c-surface,
        stroke: (left: 2pt + rgb("#B86B23"), rest: 0.5pt + c-border),
        radius: (right: 3pt),
        inset: (x: 7.5pt, y: 4.5pt),
        spacing: 4pt,
      )[
        #grid(
          columns: (64pt, 1fr),
          column-gutter: 6pt,
          align: (left + top, left + top),
          pill("ISSUE " + str(idx + 1), bg: c-amber-bg, fg: c-amber-dark, bd: c-amber-bd),
          text(size: 8.8pt, fill: c-ink)[#b],
        )
      ]
    ]
  ]
]

// ── 04. First 30 Days ──────────────────────────────────────────────────────
#if plan-items.len() > 0 [
  #rfc-section("04", "First 30 Days")
  #for (idx, raw-it) in plan-items.enumerate() [
    #let p = parse-plan-item(raw-it, idx)
    #if p.detail != "" [
      #block(spacing: 4pt)[
        #grid(
          columns: (70pt, 1fr),
          column-gutter: 8pt,
          align: (left + top, left + top),
          pill(p.phase, bg: c-terracotta-bg, fg: c-terracotta-dark, bd: c-terracotta-bd),
          text(size: 8.8pt, fill: c-body)[#p.detail],
        )
      ]
    ]
  ]
]

// ── 05. Shipped Work ───────────────────────────────────────────────────────
#if systems.len() > 0 or metrics.len() > 0 [
  #rfc-section("05", "Shipped Work")
  #if metrics.len() > 0 [
    #block(spacing: 4pt)[
      #for m in metrics [
        #let ms = if m == none { "" } else { str(m).trim() }
        #if ms != "" [
          #pill(ms, bg: c-terracotta-bg, fg: c-terracotta-dark, bd: c-terracotta-bd)
          #h(4pt)
        ]
      ]
    ]
  ]
  #for raw-sys in systems [
    #let sys-it = parse-system-item(raw-sys)
    #block(
      width: 100%,
      stroke: 0.5pt + c-border,
      radius: 3.5pt,
      inset: (x: 7.5pt, y: 4.5pt),
      spacing: 3.8pt,
    )[
      #strong(text(size: 9pt, fill: c-ink)[#sys-it.name])
      #if sys-it.url != "" [
        #h(5pt)
        #safe-link(sys-it.url, text(font: font-mono, size: 7.3pt, fill: if is-http-url(sys-it.url) { c-cobalt-dark } else { c-muted })[#sys-it.url])
      ]
      #for dom in sys-it.domains [
        #let ds = if dom == none { "" } else { str(dom).trim() }
        #if ds != "" [
          #h(4pt)
          #pill(ds, bg: c-subtle, fg: c-muted, bd: c-border)
        ]
      ]
      #if sys-it.summary != "" [
        #v(1.5pt)
        #text(size: 8.6pt, fill: c-body)[#sys-it.summary]
      ]
    ]
  ]
]

// ── 06. Questions ──────────────────────────────────────────────────────────
#if questions.len() > 0 [
  #rfc-section("06", "Questions")
  #for (idx, q) in questions.enumerate() [
    #let qs = if q == none { "" } else { str(q).trim() }
    #if qs != "" [
      #block(spacing: 3.5pt)[
        #grid(
          columns: (20pt, 1fr),
          text(font: font-mono, size: 7.6pt, weight: "bold", fill: c-cobalt-dark)[Q#(idx + 1).],
          text(size: 8.8pt, fill: c-body)[#qs],
        )
      ]
    ]
  ]
]

#if ai-disclosure != "" [
  #v(6pt)
  #block(
    width: 100%,
    fill: c-subtle,
    stroke: 0.5pt + c-border,
    radius: 3pt,
    inset: (x: 8pt, y: 5pt),
  )[
    #text(font: font-mono, size: 7.4pt, fill: c-muted)[#ai-disclosure]
  ]
]
