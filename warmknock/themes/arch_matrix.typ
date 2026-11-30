// Theme 4: arch_matrix.typ - 2-Column Header + Issue-to-Work Matrix
// Built for `--mode freelance-audit`, `--mode hackathon-sponsor`, and fast founder review.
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
  let default-phases = ("Phase 1 (Wk 1–2)", "Phase 2 (Wk 2–3)", "Phase 3 (Wk 3–4)", "Handoff (Wk 4)")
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
    (name: "Shipped System", url: "", domains: (), summary: if it == none { "" } else { str(it).trim() })
  }
}

// ── Warm Executive Matrix Palette ──────────────────────────────────────────
#let c-obsidian = rgb("#231E1C")
#let c-surface-dark = rgb("#322B28")
#let c-body = rgb("#332D2A")
#let c-muted = rgb("#6E655F")
#let c-light-bg = rgb("#FAF7F2")
#let c-subtle = rgb("#F4EFE8")
#let c-border = rgb("#E5DDD3")
#let c-cobalt = rgb("#3B527E")
#let c-cobalt-light = rgb("#B8C8E6")
#let c-cobalt-bg = rgb("#F2F5FA")
#let c-terracotta = rgb("#C85A32")
#let c-terracotta-light = rgb("#F0A98C")
#let c-terracotta-bg = rgb("#FDF2EC")
#let c-amber = rgb("#B86B23")
#let c-amber-bg = rgb("#FDF6EC")

#let font-sans = ("Helvetica Neue", "Arial", "Libertinus Serif")
#let font-mono = ("DejaVu Sans Mono",)

// ── Unpack Payload Fields ──────────────────────────────────────────────────
#let mode = str-val(data, "mode", fallback: "freelance-audit")
#let company-name = str-val(data, "company_name", fallback: "Target Startup")
#let domain = str-val(data, "domain", fallback: "")
#let company-url = str-val(data, "company_url", fallback: "")
#let founder-name = str-val(data, "founder_name", fallback: company-name + " Engineering")
#let role-track = str-val(data, "target_role_track", fallback: "Software Engineering")
#let company-size = str-val(data, "company_size", fallback: "")
#let github-owner = str-val(data, "github_owner", fallback: "")
#let github-url = str-val(data, "github_url", fallback: "")
#let date-str = str-val(data, "date_str", fallback: "2026")

#let doc-title = str-val(data, "doc_title", fallback: company-name + " - Engineering Note")
#let doc-subtitle = str-val(data, "doc_subtitle", fallback: role-track)

#let author-name = str-val(data, "author_name", fallback: "Candidate")
#let author-email = str-val(data, "author_email", fallback: "")
#let author-headline = str-val(data, "author_headline", fallback: "")
#let author-stack = str-val(data, "author_stack", fallback: "")
#let author-links = arr-val(data, "author_links")

#let company-stand = str-val(data, "company_stand", fallback: "Maps open product and repository issues to a 30-day plan and relevant shipped work.")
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
  margin: (x: 0.54in, top: 0.5in, bottom: 0.54in),
  footer: context {
    line(length: 100%, stroke: 0.5pt + c-border)
    v(3pt)
    grid(
      columns: (1fr, auto),
      text(font: font-mono, size: 7pt, fill: c-muted)[
        ENGINEERING NOTE · #company-name #if domain != "" and lower(company-name) != lower(domain) [· #domain] · #author-name · #date-str
      ],
      text(font: font-mono, size: 7pt, fill: c-muted)[
        #counter(page).display("1 / 1", both: true)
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
#set par(leading: 0.54em, spacing: 0.65em, justify: false)
#show heading: set block(sticky: true)

#let matrix-heading(label) = {
  v(6pt, weak: true)
  block(sticky: true, above: 8pt, below: 4.5pt)[
    #text(font: font-mono, size: 7.8pt, weight: "bold", fill: c-obsidian, tracking: 0.5pt)[
      ▪ #upper(label)
    ]
  ]
}

// ── Obsidian Masthead Banner ───────────────────────────────────────────────
#block(
  width: 100%,
  fill: c-obsidian,
  radius: 5pt,
  inset: (x: 12pt, y: 10pt),
)[
  #grid(
    columns: (1fr, auto),
    align: (left + horizon, right + horizon),
    text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-cobalt-light, tracking: 0.6pt)[
      ENGINEERING NOTE · #upper(mode)
    ],
    text(font: font-mono, size: 7.2pt, fill: rgb("#BDB4AC"))[#date-str],
  )
  #v(3pt)
  #text(size: 14.8pt, weight: "bold", fill: rgb("#FAF7F2"), tracking: -0.2pt)[#doc-title]
  #if doc-subtitle != "" [
    #v(2pt)
    #text(size: 9pt, fill: rgb("#DED6CD"))[#doc-subtitle]
  ]
  #if metrics.len() > 0 [
    #v(5pt)
    #for m in metrics [
      #let ms = if m == none { "" } else { str(m).trim() }
      #if ms != "" [
        #box(
          fill: c-surface-dark,
          stroke: 0.5pt + rgb("#4A403C"),
          radius: 3pt,
          inset: (x: 5.5pt, y: 2pt),
          text(font: font-mono, size: 7pt, weight: "bold", fill: c-terracotta-light)[#ms],
        )
        #h(4pt)
      ]
    ]
  ]
]
#v(6pt)

// ── Structured 2-Column Header Cards ───────────────────────────────────────
#grid(
  columns: (1fr, 1fr),
  column-gutter: 8pt,
  block(
    width: 100%,
    fill: c-light-bg,
    stroke: 0.5pt + c-border,
    radius: 4pt,
    inset: (x: 9pt, y: 7pt),
  )[
    #text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-cobalt)[COMPANY]
    #v(3pt)
    #strong(text(fill: c-obsidian)[#company-name])
    #if domain != "" [ · #safe-link(company-url, text(font: font-mono, size: 7.6pt, fill: c-cobalt)[#domain])]
    #linebreak()
    #text(size: 8.4pt, fill: c-muted)[Prepared for: ] #text(size: 8.4pt, weight: "medium", fill: c-obsidian)[#founder-name]
    #if company-size != "" [ · #text(size: 8.2pt, fill: c-muted)[#company-size]]
    #if github-owner != "" [
      #linebreak()
      #text(size: 8.2pt, fill: c-muted)[GitHub: ] #safe-link(github-url, text(font: font-mono, size: 7.6pt, fill: c-cobalt)[github.com/#github-owner])
    ]
  ],
  block(
    width: 100%,
    fill: c-light-bg,
    stroke: 0.5pt + c-border,
    radius: 4pt,
    inset: (x: 9pt, y: 7pt),
  )[
    #text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-terracotta)[AUTHOR]
    #v(3pt)
    #strong(text(fill: c-obsidian)[#author-name])
    #if author-email != "" [ · #text(font: font-mono, size: 7.5pt, fill: c-muted)[#author-email]]
    #if author-headline != "" [
      #linebreak()
      #text(size: 8.3pt, fill: c-body)[#author-headline]
    ]
    #if clean-links.len() > 0 [
      #linebreak()
      #for (i, lnk) in clean-links.enumerate() [
        #if i > 0 [ · ]
        #safe-link(lnk.url, text(font: font-mono, size: 7.4pt, fill: if is-http-url(lnk.url) { c-cobalt } else { c-muted })[#lnk.display])
      ]
    ]
  ],
)

// ── Summary + Optional Note / PR Banner ────────────────────────────────────
#v(5pt)
#block(
  width: 100%,
  stroke: (left: 2.4pt + c-cobalt, rest: 0.5pt + c-border),
  fill: white,
  radius: (right: 3.5pt),
  inset: (x: 9pt, y: 6pt),
)[
  #text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-cobalt)[SUMMARY]
  #v(2pt)
  #text(size: 8.9pt, fill: c-obsidian)[#company-stand]
  #if human-note != "" [
    #v(2.5pt)
    #text(font: font-mono, size: 7.3pt, weight: "bold", fill: c-cobalt)[NOTE: ]
    #text(size: 8.5pt, fill: c-body)[#human-note]
  ]
  #if pr-url != "" [
    #v(2.5pt)
    #text(font: font-mono, size: 7.3pt, weight: "bold", fill: c-terracotta)[PULL REQUEST: ]
    #safe-link(pr-url, text(font: font-mono, size: 7.6pt, fill: c-cobalt)[#pr-url])
  ]
]

// ── Centerpiece: Open Gaps -> First 30 Days -> Shipped Work Matrix ─────────
#let row-count = calc.max(bottlenecks.len(), calc.max(plan-items.len(), systems.len()))
#if row-count > 0 [
  #matrix-heading("Open Gaps, First 30 Days & Shipped Work")
  #table(
    columns: (22pt, 1.15fr, 1.15fr, 1fr),
    stroke: 0.5pt + c-border,
    inset: (x: 6.5pt, y: 5.5pt),
    fill: (col, row) => if row == 0 { c-subtle } else if calc.rem(row, 2) == 0 { c-light-bg } else { white },
    align: (center + top, left + top, left + top, left + top),
    table.header(
      text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-obsidian)[\#],
      text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-amber)[OPEN GAP / ISSUE],
      text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-cobalt)[FIRST 30 DAYS],
      text(font: font-mono, size: 7.1pt, weight: "bold", fill: c-terracotta)[SHIPPED WORK],
    ),
    ..for idx in range(row-count) {
      let b-text = if idx < bottlenecks.len() and bottlenecks.at(idx) != none {
        str(bottlenecks.at(idx)).trim()
      } else {
        "Core product and SDK reliability."
      }
      let plan-cell = if idx < plan-items.len() {
        let p = parse-plan-item(plan-items.at(idx), idx)
        [#strong[#p.phase:] #p.detail]
      } else {
        [Scoped fix, tests, and rollout.]
      }
      let sys-cell = if idx < systems.len() {
        let s = parse-system-item(systems.at(idx))
        [
          #strong[#s.name]#if s.url != "" [ #safe-link(s.url, text(font: font-mono, size: 6.8pt, fill: if is-http-url(s.url) { c-cobalt } else { c-muted })[\[repo\]])]#if s.summary != "" [: #text(size: 8.2pt)[#s.summary]]
        ]
      } else if metrics.len() > 0 or author-stack != "" {
        let m-joined = metrics.filter(m => m != none and str(m).trim() != "").map(m => str(m).trim()).join(" · ")
        [
          #if m-joined != "" [#strong[Prior work:] #text(size: 8.2pt)[#m-joined]]
          #if author-stack != "" [#if m-joined != "" [ · ]#text(size: 8.1pt, fill: c-muted)[Stack: #author-stack]]
        ]
      } else {
        [#text(size: 8.2pt)[Prior production systems]]
      }
      (
        text(font: font-mono, size: 7.4pt, weight: "bold", fill: c-muted)[0#(idx + 1)],
        text(size: 8.5pt, fill: c-obsidian)[#b-text],
        text(size: 8.5pt, fill: c-body)[#plan-cell],
        sys-cell,
      )
    }
  )
]

// ── 2-Column Bottom Grid: Live Signals + Stack vs Questions ────────────────
#if signals.len() > 0 or stack-items.len() > 0 or questions.len() > 0 [
  #v(4pt)
  #grid(
    columns: (1fr, 1fr),
    column-gutter: 10pt,
    [
      #if signals.len() > 0 [
        #matrix-heading("Open Gaps & Live Signals")
        #for sig in signals [
          #let s = if sig == none { "" } else { str(sig).trim() }
          #if s != "" [
            #block(spacing: 3.5pt)[
              #text(font: font-mono, size: 7.5pt, weight: "bold", fill: c-cobalt)[› ]
              #text(size: 8.4pt)[#s]
            ]
          ]
        ]
      ]
      #if stack-items.len() > 0 [
        #v(3pt)
        #for st in stack-items [
          #let s = if st == none { "" } else { str(st).trim() }
          #if s != "" [
            #block(spacing: 3.5pt)[
              #text(font: font-mono, size: 7.5pt, fill: c-muted)[• ]
              #text(size: 8.3pt, fill: c-muted)[#s]
            ]
          ]
        ]
      ]
    ],
    [
      #if questions.len() > 0 [
        #matrix-heading("Questions")
        #for (idx, q) in questions.enumerate() [
          #let qs = if q == none { "" } else { str(q).trim() }
          #if qs != "" [
            #block(
              width: 100%,
              fill: c-light-bg,
              stroke: 0.5pt + c-border,
              radius: 3pt,
              inset: (x: 7pt, y: 4.5pt),
              spacing: 4pt,
            )[
              #text(font: font-mono, size: 7.4pt, weight: "bold", fill: c-cobalt)[Q#(idx + 1) ]
              #text(size: 8.4pt, fill: c-obsidian)[#qs]
            ]
          ]
        ]
      ]
    ],
  )
]

#if ai-disclosure != "" [
  #v(5pt)
  #block(
    width: 100%,
    fill: c-subtle,
    stroke: 0.5pt + c-border,
    radius: 3pt,
    inset: (x: 7pt, y: 4pt),
  )[
    #text(font: font-mono, size: 7pt, fill: c-muted)[#ai-disclosure]
  ]
]
