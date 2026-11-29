// Theme 2: linear_minimal.typ — Swiss / Linear Monochrome Engineering Memo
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
      name: str-val(it, "name", fallback: "Shipped System"),
      url: str-val(it, "url"),
      domains: arr-val(it, "domains"),
      summary: str-val(it, "summary"),
    )
  } else {
    (name: "Project", url: "", domains: (), summary: if it == none { "" } else { str(it).trim() })
  }
}

// ── Swiss Monochrome + Single Cobalt Accent Bar Palette ────────────────────
#let c-obsidian = rgb("#09090B")
#let c-charcoal = rgb("#27272A")
#let c-secondary = rgb("#52525B")
#let c-muted = rgb("#71717A")
#let c-hairline = rgb("#E4E4E7")
#let c-whisper = rgb("#F4F4F5")
#let c-canvas = rgb("#FAFAFA")
#let c-accent = rgb("#2563EB")
#let c-emerald = rgb("#059669")

#let font-sans = ("Helvetica Neue", "Arial", "Libertinus Serif")
#let font-mono = ("DejaVu Sans Mono",)

// ── Unpack Payload Fields ──────────────────────────────────────────────────
#let mode = str-val(data, "mode", fallback: "internship")
#let company-name = str-val(data, "company_name", fallback: "Target Startup")
#let domain = str-val(data, "domain", fallback: "")
#let company-url = str-val(data, "company_url", fallback: "")
#let founder-name = str-val(data, "founder_name", fallback: company-name + " Team")
#let role-track = str-val(data, "target_role_track", fallback: "Software Engineering")
#let open-role = str-val(data, "open_role", fallback: "")
#let open-role-url = str-val(data, "open_role_url", fallback: "")
#let github-owner = str-val(data, "github_owner", fallback: "")
#let github-url = str-val(data, "github_url", fallback: "")
#let date-str = str-val(data, "date_str", fallback: "2026")

#let doc-title = str-val(data, "doc_title", fallback: company-name + " — Engineering Memo")
#let doc-subtitle = str-val(data, "doc_subtitle", fallback: role-track)

#let author-name = str-val(data, "author_name", fallback: "Engineering Candidate")
#let author-email = str-val(data, "author_email", fallback: "")
#let author-headline = str-val(data, "author_headline", fallback: "")
#let author-stack = str-val(data, "author_stack", fallback: "")
#let author-links = arr-val(data, "author_links")

#let company-stand = str-val(data, "company_stand", fallback: "Technical memo distilled from live product surfaces and public engineering signals.")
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
  margin: (x: 0.72in, top: 0.62in, bottom: 0.62in),
  footer: context {
    grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      text(font: font-mono, size: 7pt, fill: c-muted)[
        #company-name #if domain != "" and lower(company-name) != lower(domain) [· #domain] — prepared by #author-name
      ],
      text(font: font-mono, size: 7pt, fill: c-muted)[
        #counter(page).display("01 / 01", both: true)
      ],
    )
  },
)

#set text(
  font: font-sans,
  size: 9.4pt,
  fill: c-charcoal,
  number-type: "lining",
  number-width: "tabular",
  fallback: true,
)
#set par(leading: 0.62em, spacing: 0.8em, justify: false)
#show heading: set block(sticky: true)

// ── Signature Understated Split Bar (Obsidian + Precision Cobalt) ──────────
#grid(
  columns: (3.2fr, 1fr),
  column-gutter: 0pt,
  rect(width: 100%, height: 2.2pt, fill: c-obsidian),
  rect(width: 100%, height: 2.2pt, fill: c-accent),
)
#v(10pt)

// ── Minimalist Swiss Masthead ──────────────────────────────────────────────
#text(font: font-mono, size: 7.4pt, fill: c-muted, tracking: 0.8pt)[
  TECHNICAL MEMORANDUM · #upper(mode)
]
#v(4pt)
#text(size: 17pt, weight: "bold", fill: c-obsidian, tracking: -0.35pt)[#doc-title]
#if doc-subtitle != "" [
  #v(2pt)
  #text(size: 9.8pt, fill: c-secondary)[#doc-subtitle]
]
#v(10pt)

// ── Monochrome Memo Header Strip ───────────────────────────────────────────
#line(length: 100%, stroke: 0.5pt + c-hairline)
#v(5pt)
#grid(
  columns: (68pt, 1fr, 68pt, 1fr),
  row-gutter: 5pt,
  column-gutter: 8pt,
  text(font: font-mono, size: 7.2pt, fill: c-muted)[TO],
  text(size: 8.8pt, weight: "medium", fill: c-obsidian)[#founder-name (#company-name)],
  text(font: font-mono, size: 7.2pt, fill: c-muted)[DATE],
  text(font: font-mono, size: 8.2pt, fill: c-secondary)[#date-str],

  text(font: font-mono, size: 7.2pt, fill: c-muted)[FROM],
  [
    #text(size: 8.8pt, weight: "medium", fill: c-obsidian)[#author-name]
    #if author-email != "" [ · #text(font: font-mono, size: 7.6pt, fill: c-muted)[#author-email]]
  ],
  text(font: font-mono, size: 7.2pt, fill: c-muted)[SURFACE],
  [
    #if domain != "" [#safe-link(company-url, text(font: font-mono, size: 8pt, fill: c-accent)[#domain])] else [—]
    #if github-owner != "" [ · #safe-link(github-url, text(font: font-mono, size: 7.8pt, fill: c-secondary)[gh/#github-owner])]
  ],
)
#if author-headline != "" or clean-links.len() > 0 or pr-url != "" [
  #v(4pt)
  #grid(
    columns: (68pt, 1fr),
    column-gutter: 8pt,
    text(font: font-mono, size: 7.2pt, fill: c-muted)[PROFILE],
    [
      #if author-headline != "" [#text(size: 8.4pt, fill: c-secondary)[#author-headline]]
      #for (i, lnk) in clean-links.enumerate() [
        #if author-headline != "" or i > 0 [ · ]
        #safe-link(lnk.url, text(font: font-mono, size: 7.6pt, fill: if is-http-url(lnk.url) { c-obsidian } else { c-muted })[#lnk.display])
      ]
      #if pr-url != "" [
        #if author-headline != "" or clean-links.len() > 0 [ · ]
        #safe-link(pr-url, text(font: font-mono, size: 7.6pt, weight: "bold", fill: c-emerald)[PR: #pr-url])
      ]
    ],
  )
]
#v(5pt)
#line(length: 100%, stroke: 0.5pt + c-hairline)

#if human-note != "" [
  #v(6pt)
  #block(
    width: 100%,
    fill: c-canvas,
    stroke: (left: 1.8pt + c-obsidian),
    inset: (left: 9pt, right: 6pt, y: 5pt),
  )[
    #text(font: font-mono, size: 7.2pt, fill: c-muted)[OBSERVATION NOTE — ]
    #text(size: 8.9pt, fill: c-obsidian)[#human-note]
  ]
]

// ── Swiss Left-Rail Section Helper ─────────────────────────────────────────
#let swiss-rail(idx, label, body-content) = {
  v(7pt, weak: true)
  line(length: 100%, stroke: 0.5pt + c-whisper)
  v(6pt)
  grid(
    columns: (92pt, 1fr),
    column-gutter: 16pt,
    align: (left + top, left + top),
    block(sticky: true)[
      #text(font: font-mono, size: 7.2pt, fill: c-accent, weight: "bold")[#idx]
      #linebreak()
      #text(font: font-mono, size: 7.6pt, weight: "bold", fill: c-obsidian, tracking: 0.3pt)[#label]
    ],
    body-content,
  )
}

// ── 01 / THESIS & SIGNALS ──────────────────────────────────────────────────
#swiss-rail("01", "CONTEXT & SIGNALS")[
  #text(fill: c-obsidian)[#company-stand]
  #if signals.len() > 0 [
    #v(5pt)
    #for sig in signals [
      #let s = if sig == none { "" } else { str(sig).trim() }
      #if s != "" [
        #block(spacing: 4pt)[
          #grid(
            columns: (10pt, 1fr),
            text(font: font-mono, size: 8pt, fill: c-muted)[–],
            text(size: 9pt, fill: c-charcoal)[#s],
          )
        ]
      ]
    ]
  ]
]

// ── 02 / ARCHITECTURE ──────────────────────────────────────────────────────
#if stack-items.len() > 0 or author-stack != "" [
  #swiss-rail("02", "SYSTEM STACK")[
    #if stack-items.len() > 0 [
      #for st in stack-items [
        #let s = if st == none { "" } else { str(st).trim() }
        #if s != "" [
          #block(spacing: 4pt)[
            #grid(
              columns: (10pt, 1fr),
              text(font: font-mono, size: 8pt, fill: c-muted)[–],
              text(size: 9pt, fill: c-charcoal)[#s],
            )
          ]
        ]
      ]
    ] else [
      #text(size: 9pt, fill: c-charcoal)[Core stack alignment: #author-stack]
    ]
  ]
]

// ── 03 / BOTTLENECKS ───────────────────────────────────────────────────────
#if bottlenecks.len() > 0 [
  #swiss-rail("03", "OPPORTUNITIES")[
    #for (idx, item) in bottlenecks.enumerate() [
      #let b = if item == none { "" } else { str(item).trim() }
      #if b != "" [
        #block(spacing: 5pt)[
          #grid(
            columns: (18pt, 1fr),
            text(font: font-mono, size: 7.4pt, weight: "bold", fill: c-obsidian)[0#(idx + 1)],
            text(size: 9pt, fill: c-charcoal)[#b],
          )
        ]
      ]
    ]
  ]
]

// ── 04 / EXECUTION PLAN ────────────────────────────────────────────────────
#if plan-items.len() > 0 [
  #swiss-rail("04", "30-DAY PLAN")[
    #for (idx, raw-it) in plan-items.enumerate() [
      #let p = parse-plan-item(raw-it, idx)
      #if p.detail != "" [
        #block(spacing: 5pt)[
          #grid(
            columns: (68pt, 1fr),
            column-gutter: 7pt,
            align: (left + top, left + top),
            box(
              fill: c-whisper,
              radius: 2pt,
              inset: (x: 5pt, y: 1.8pt),
              text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-obsidian)[#p.phase],
            ),
            text(size: 9pt, fill: c-charcoal)[#p.detail],
          )
        ]
      ]
    ]
  ]
]

// ── 05 / SHIPPED PROOF ─────────────────────────────────────────────────────
#if systems.len() > 0 or metrics.len() > 0 [
  #swiss-rail("05", "SHIPPED PROOF")[
    #if metrics.len() > 0 [
      #block(spacing: 5pt)[
        #for (i, m) in metrics.enumerate() [
          #let ms = if m == none { "" } else { str(m).trim() }
          #if ms != "" [
            #if i > 0 [ #text(fill: c-muted)[ · ] ]
            #text(font: font-mono, size: 7.7pt, weight: "bold", fill: c-emerald)[#ms]
          ]
        ]
      ]
    ]
    #for raw-sys in systems [
      #let sys-it = parse-system-item(raw-sys)
      #block(spacing: 5pt)[
        #strong(text(fill: c-obsidian)[#sys-it.name])
        #if sys-it.url != "" [
          #h(4pt)
          #safe-link(sys-it.url, text(font: font-mono, size: 7.4pt, fill: if is-http-url(sys-it.url) { c-accent } else { c-muted })[#sys-it.url])
        ]
        #if sys-it.summary != "" [ — #text(size: 8.9pt, fill: c-charcoal)[#sys-it.summary]]
      ]
    ]
  ]
]

// ── 06 / OPEN QUESTIONS ────────────────────────────────────────────────────
#if questions.len() > 0 [
  #swiss-rail("06", "DISCUSSION")[
    #for (idx, q) in questions.enumerate() [
      #let qs = if q == none { "" } else { str(q).trim() }
      #if qs != "" [
        #block(spacing: 4.5pt)[
          #grid(
            columns: (20pt, 1fr),
            text(font: font-mono, size: 7.5pt, fill: c-muted)[Q#(idx + 1)],
            text(size: 9pt, fill: c-charcoal)[#qs],
          )
        ]
      ]
    ]
  ]
]

#if ai-disclosure != "" [
  #v(8pt)
  #line(length: 100%, stroke: 0.5pt + c-hairline)
  #v(4pt)
  #text(font: font-mono, size: 7.2pt, fill: c-muted)[#ai-disclosure]
]
