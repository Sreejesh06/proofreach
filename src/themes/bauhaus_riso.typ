// Theme 5: bauhaus_riso.typ — Warm Newsprint, Architectural Ink Grid & Bauhaus Spine Note
// Transplanted from `tilo.so` Design DNA (`#f0e9d8` newsprint, `#141412` ink, `#d0291c` coral, `#1f45a6` cobalt, `#f2b51c` yellow).
// Security Contract: Reads ALL dynamic input strictly via `json(bytes(sys.inputs.payload))`.
// Zero string interpolation, zero `#eval()`, protocol-allowlisted `#link()`, zero AI-slop phrasing, Typst 0.15+ clean.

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
  let default-phases = ("Week 1-2", "Week 2-3", "Week 3-4", "Week 4+")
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
      name: str-val(it, "name", fallback: "Shipped system"),
      url: str-val(it, "url"),
      domains: arr-val(it, "domains"),
      summary: str-val(it, "summary"),
    )
  } else {
    (name: "Project", url: "", domains: (), summary: if it == none { "" } else { str(it).trim() })
  }
}

// ── `tilo.so` Risograph & Bauhaus Poster Tokens ────────────────────────────
#let c-paper = rgb("#F0E9D8")
#let c-surface = rgb("#EBE3CF")
#let c-inset = rgb("#F7F2E6")
#let c-ink = rgb("#141412")
#let c-muted = rgb("#5D584E")
#let c-red = rgb("#D0291C")
#let c-blue = rgb("#1F45A6")
#let c-yellow = rgb("#F2B51C")
#let c-on-red = rgb("#F8F2E4")
#let c-on-blue = rgb("#F8F2E4")
#let c-sage = rgb("#2D6A4F")
#let c-hairline = rgb("#C6BDA8")

#let font-sans = ("Helvetica Neue", "Arial", "Libertinus Serif")
#let font-mono = ("DejaVu Sans Mono",)

// ── Unpack Payload Fields ──────────────────────────────────────────────────
#let mode = str-val(data, "mode", fallback: "internship")
#let company-name = str-val(data, "company_name", fallback: "Target startup")
#let domain = str-val(data, "domain", fallback: "")
#let company-url = str-val(data, "company_url", fallback: "")
#let founder-name = str-val(data, "founder_name", fallback: company-name + " team")
#let role-track = str-val(data, "target_role_track", fallback: "Software engineering")
#let open-role = str-val(data, "open_role", fallback: "")
#let open-role-url = str-val(data, "open_role_url", fallback: "")
#let company-size = str-val(data, "company_size", fallback: "")
#let github-owner = str-val(data, "github_owner", fallback: "")
#let github-url = str-val(data, "github_url", fallback: "")
#let date-str = str-val(data, "date_str", fallback: "2026")

#let doc-title = str-val(data, "doc_title", fallback: company-name + ": architecture notes & 30-day plan")
#let doc-subtitle = str-val(data, "doc_subtitle", fallback: role-track)

#let author-name = str-val(data, "author_name", fallback: "Candidate")
#let author-email = str-val(data, "author_email", fallback: "")
#let author-headline = str-val(data, "author_headline", fallback: "")
#let author-stack = str-val(data, "author_stack", fallback: "")
#let author-links = arr-val(data, "author_links")
#let clean-links = author-links.map(parse-link-item).filter(it => it.display != "")

#let company-stand = str-val(data, "company_stand", fallback: "Notes compiled from public product pages, docs, and repository activity.")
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

// ── Page & Typography Setup (Warm Newsprint Canvas) ────────────────────────
#set document(title: doc-title, author: author-name)
#set page(
  paper: "us-letter",
  fill: c-paper,
  margin: (x: 0.48in, top: 0.44in, bottom: 0.48in),
  footer: context {
    block(
      width: 100%,
      fill: c-ink,
      inset: (x: 8pt, y: 4.5pt),
    )[
      #grid(
        columns: (1fr, auto),
        align: (left + horizon, right + horizon),
        text(font: font-mono, size: 6.8pt, fill: c-paper)[
          [ PROOFREACH ] #company-name #if domain != "" and lower(company-name) != lower(domain) [·· #domain] ·· #author-name
        ],
        text(font: font-mono, size: 6.8pt, fill: c-yellow)[
          [ #counter(page).display("01 / 01", both: true) ]
        ],
      )
    ]
  },
)

#set text(
  font: font-sans,
  size: 8.9pt,
  fill: c-ink,
  number-type: "lining",
  number-width: "tabular",
  fallback: true,
)
#set par(leading: 0.52em, spacing: 0.58em, justify: false)
#show heading: set block(sticky: true)

// ── Top Bracketed Poster Chrome Bar ────────────────────────────────────────
#block(
  width: 100%,
  stroke: 1.8pt + c-ink,
  fill: c-inset,
)[
  // Chrome strip
  #block(
    width: 100%,
    fill: c-ink,
    inset: (x: 9pt, y: 5pt),
  )[
    #grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      [
        #box(width: 7pt, height: 7pt, fill: c-blue, baseline: 10%)
        #h(3pt)
        #box(width: 7pt, height: 7pt, fill: c-red, baseline: 10%)
        #h(3pt)
        #box(width: 7pt, height: 7pt, fill: c-yellow, baseline: 10%)
        #h(6pt)
        #text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-paper, tracking: 0.5pt)[
          [ ENGINEERING TEARDOWN ]
        ]
      ],
      [
        #box(
          fill: c-yellow,
          inset: (x: 5.5pt, y: 1.8pt),
          text(font: font-mono, size: 6.9pt, weight: "bold", fill: c-ink)[
            [ #upper(mode) ]
          ],
        )
        #h(5pt)
        #text(font: font-mono, size: 7pt, fill: c-paper)[#date-str]
      ],
    )
  ]

  // 8:4 Poster Hero Row (Title Cell + Bauhaus Geometric Composition Cell)
  #table(
    columns: (1fr, 118pt),
    stroke: (x, y) => (
      top: 0pt,
      bottom: 1.6pt + c-ink,
      left: if x == 1 { 1.6pt + c-ink } else { 0pt },
      right: 0pt,
    ),
    fill: (col, row) => if col == 1 { c-surface } else { c-inset },
    inset: (col, row) => if col == 1 { (x: 7pt, y: 7pt) } else { (x: 10pt, y: 8pt) },
    align: (left + horizon, center + horizon),
    [
      #text(size: 15pt, weight: "bold", fill: c-ink, tracking: -0.3pt)[#doc-title]
      #if doc-subtitle != "" [
        #v(2pt)
        #text(size: 9.2pt, weight: "medium", fill: c-muted)[#doc-subtitle]
      ]
      #if metrics.len() > 0 [
        #v(5pt)
        #for m in metrics [
          #let ms = if m == none { "" } else { str(m).trim() }
          #if ms != "" [
            #box(
              fill: c-yellow,
              stroke: 0.7pt + c-ink,
              inset: (x: 5pt, y: 1.8pt),
              text(font: font-mono, size: 6.8pt, weight: "bold", fill: c-ink)[#ms],
            )
            #h(4pt)
          ]
        ]
      ]
    ],
    // Bauhaus Geometric Art Cell
    grid(
      columns: (28pt, 28pt, 28pt),
      rows: (22pt, 22pt),
      gutter: 3pt,
      rect(width: 100%, height: 100%, fill: c-blue, stroke: 0.8pt + c-ink),
      circle(radius: 10.5pt, fill: c-red, stroke: 0.8pt + c-ink),
      rect(width: 100%, height: 100%, fill: c-yellow, stroke: 0.8pt + c-ink),
      circle(radius: 10.5pt, fill: c-ink),
      rect(width: 100%, height: 100%, fill: c-inset, stroke: 0.8pt + c-ink),
      circle(radius: 10.5pt, fill: c-blue, stroke: 0.8pt + c-ink),
    ),
  )

  // 4:8 Premise & `dt ·· dd` Index Row
  #table(
    columns: (175pt, 1fr),
    stroke: (x, y) => (
      top: 0pt,
      bottom: 0pt,
      left: if x == 1 { 1.6pt + c-ink } else { 0pt },
      right: 0pt,
    ),
    fill: (col, row) => if col == 0 { c-red } else { c-paper },
    inset: (x: 9pt, y: 7pt),
    align: (left + horizon, left + horizon),
    [
      #text(font: font-mono, size: 6.8pt, weight: "bold", fill: c-on-red, tracking: 0.4pt)[TARGET & READER]
      #v(2.5pt)
      #text(size: 9.8pt, weight: "bold", fill: c-on-red)[#company-name]
      #linebreak()
      #text(size: 8.2pt, fill: c-on-red)[For #founder-name]
      #if company-size != "" [
        #linebreak()
        #text(font: font-mono, size: 7pt, fill: c-on-red)[#company-size]
      ]
    ],
    [
      #grid(
        columns: (64pt, 1fr),
        row-gutter: 3.2pt,
        column-gutter: 5pt,
        text(font: font-mono, size: 7pt, fill: c-muted)[author ··],
        [
          #strong[#author-name]
          #if author-email != "" [ · #text(font: font-mono, size: 7.2pt, fill: c-muted)[#author-email]]
        ],
        text(font: font-mono, size: 7pt, fill: c-muted)[surface ··],
        [
          #if domain != "" [#safe-link(company-url, text(font: font-mono, size: 7.4pt, fill: if is-http-url(company-url) { c-blue } else { c-ink })[#domain])] else [n/a]
          #if github-owner != "" [ · #safe-link(github-url, text(font: font-mono, size: 7.3pt, fill: if is-http-url(github-url) { c-blue } else { c-ink })[github.com/#github-owner])]
          #if open-role != "" [ · #safe-link(open-role-url, text(size: 7.8pt, weight: "medium", fill: c-ink)[#open-role])]
        ],
        ..(if author-headline != "" or clean-links.len() > 0 or pr-url != "" {
          (
            text(font: font-mono, size: 7pt, fill: c-muted)[links ··],
            [
              #if author-headline != "" [#text(size: 8pt, fill: c-ink)[#author-headline]]
              #for (i, lnk) in clean-links.enumerate() [
                #if author-headline != "" or i > 0 [ · ]
                #safe-link(lnk.url, text(font: font-mono, size: 7.2pt, fill: if is-http-url(lnk.url) { c-blue } else { c-muted })[#lnk.display])
              ]
              #if pr-url != "" [
                #if author-headline != "" or clean-links.len() > 0 [ · ]
                #safe-link(pr-url, text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-sage)[PR: #pr-url])
              ]
            ],
          )
        } else { () }),
      )
    ],
  )
]

#if human-note != "" [
  #v(4pt)
  #block(
    width: 100%,
    fill: c-yellow,
    stroke: 1.2pt + c-ink,
    inset: (x: 9pt, y: 5pt),
  )[
    #text(font: font-mono, size: 7pt, weight: "bold", fill: c-ink)[[ DIRECT NOTE ] ]
    #text(size: 8.6pt, weight: "medium", fill: c-ink)[#human-note]
  ]
]

// ── Spine-Connected Circular `.node` Section Helper ────────────────────────
#let spine-step(num, label, node-fill: c-red, node-fg: c-on-red, is-last: false, body-content) = {
  block(width: 100%, above: 5pt, below: 0pt)[
    #grid(
      columns: (24pt, 1fr),
      column-gutter: 8pt,
      align: (center + top, left + top),
      block(sticky: true, width: 24pt)[
        #align(center)[
          #if is-last [
            #rect(
              width: 17pt,
              height: 17pt,
              fill: c-ink,
              stroke: 1pt + c-ink,
              align(center + horizon)[
                #text(font: font-mono, size: 6.8pt, weight: "bold", fill: c-yellow)[#num]
              ],
            )
          ] else [
            #circle(
              radius: 9pt,
              fill: node-fill,
              stroke: 1pt + c-ink,
              align(center + horizon)[
                #text(font: font-mono, size: 6.8pt, weight: "bold", fill: node-fg)[#num]
              ],
            )
            #v(-2pt)
            #line(start: (0pt, 0pt), end: (0pt, 18pt), stroke: 2pt + c-red)
          ]
        ]
      ],
      block(
        width: 100%,
        fill: c-inset,
        stroke: 1pt + c-ink,
        inset: (x: 9pt, y: 6pt),
      )[
        #block(sticky: true, below: 3.5pt)[
          #text(font: font-mono, size: 7.4pt, weight: "bold", fill: c-ink, tracking: 0.4pt)[
            #upper(label)
          ]
        ]
        #body-content
      ],
    )
  ]
}

// ── 01. Product Context & Live Signals ─────────────────────────────────────
#spine-step("01", "Product context & live signals", node-fill: c-red, node-fg: c-on-red)[
  #text(size: 8.8pt, fill: c-ink)[#company-stand]
  #if signals.len() > 0 [
    #v(3pt)
    #for sig in signals [
      #let s = if sig == none { "" } else { str(sig).trim() }
      #if s != "" [
        #block(spacing: 3pt)[
          #grid(
            columns: (10pt, 1fr),
            text(font: font-mono, size: 7.5pt, weight: "bold", fill: c-red)[+],
            text(size: 8.6pt)[#s],
          )
        ]
      ]
    ]
  ]
]

// ── 02. System Stack ───────────────────────────────────────────────────────
#if stack-items.len() > 0 or author-stack != "" [
  #spine-step("02", "Observed stack & architecture", node-fill: c-yellow, node-fg: c-ink)[
    #if stack-items.len() > 0 [
      #for st in stack-items [
        #let s = if st == none { "" } else { str(st).trim() }
        #if s != "" [
          #block(spacing: 3pt)[
            #grid(
              columns: (10pt, 1fr),
              text(font: font-mono, size: 7.5pt, weight: "bold", fill: c-blue)[·],
              text(size: 8.6pt)[#s],
            )
          ]
        ]
      ]
    ] else [
      #text(size: 8.6pt)[Stack focus: #author-stack]
    ]
  ]
]

// ── 03. Open Issues & Bottlenecks ──────────────────────────────────────────
#if bottlenecks.len() > 0 [
  #spine-step("03", "Open bottlenecks & edge cases", node-fill: c-red, node-fg: c-on-red)[
    #for (idx, item) in bottlenecks.enumerate() [
      #let b = if item == none { "" } else { str(item).trim() }
      #if b != "" [
        #block(spacing: 3.5pt)[
          #grid(
            columns: (22pt, 1fr),
            text(font: font-mono, size: 7.2pt, weight: "bold", fill: c-red)[0#(idx + 1).],
            text(size: 8.7pt, fill: c-ink)[#b],
          )
        ]
      ]
    ]
  ]
]

// ── 04. 30-Day Contribution Plan ───────────────────────────────────────────
#if plan-items.len() > 0 [
  #spine-step("04", "30-day execution plan", node-fill: c-blue, node-fg: c-on-blue)[
    #for (idx, raw-it) in plan-items.enumerate() [
      #let p = parse-plan-item(raw-it, idx)
      #if p.detail != "" [
        #block(spacing: 4pt)[
          #grid(
            columns: (68pt, 1fr),
            column-gutter: 7pt,
            align: (left + top, left + top),
            box(
              fill: c-yellow,
              stroke: 0.7pt + c-ink,
              inset: (x: 4.5pt, y: 1.5pt),
              text(font: font-mono, size: 6.9pt, weight: "bold", fill: c-ink)[#p.phase],
            ),
            text(size: 8.7pt, fill: c-ink)[#p.detail],
          )
        ]
      ]
    ]
  ]
]

// ── 05. Shipped Systems & Track Record ─────────────────────────────────────
#if systems.len() > 0 [
  #spine-step("05", "Shipped systems & track record", node-fill: c-yellow, node-fg: c-ink, is-last: questions.len() == 0)[
    #for raw-sys in systems [
      #let sys-it = parse-system-item(raw-sys)
      #block(spacing: 4pt)[
        #strong[#sys-it.name]
        #if sys-it.url != "" [
          #h(4pt)
          #safe-link(sys-it.url, text(font: font-mono, size: 7.2pt, fill: if is-http-url(sys-it.url) { c-blue } else { c-muted })[#sys-it.url])
        ]
        #if sys-it.summary != "" [: #text(size: 8.6pt, fill: c-ink)[#sys-it.summary]]
      ]
    ]
  ]
]

// ── 06. Questions for a 15-Minute Sync ─────────────────────────────────────
#if questions.len() > 0 [
  #spine-step("06", "Questions for a 15-minute call", node-fill: c-ink, node-fg: c-yellow, is-last: true)[
    #for (idx, q) in questions.enumerate() [
      #let qs = if q == none { "" } else { str(q).trim() }
      #if qs != "" [
        #block(spacing: 3.5pt)[
          #grid(
            columns: (20pt, 1fr),
            text(font: font-mono, size: 7.3pt, weight: "bold", fill: c-blue)[Q#(idx + 1)],
            text(size: 8.6pt, fill: c-ink)[#qs],
          )
        ]
      ]
    ]
  ]
]

#if ai-disclosure != "" [
  #v(4pt)
  #block(
    width: 100%,
    fill: c-surface,
    stroke: 0.8pt + c-ink,
    inset: (x: 8pt, y: 4pt),
  )[
    #text(font: font-mono, size: 6.9pt, fill: c-muted)[#ai-disclosure]
  ]
]
