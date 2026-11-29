import React, { useEffect, useMemo, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { Magnetic, SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";
import { DEMO_COMPANIES, PdfThemeId } from "../lib/studioApi";

gsap.registerPlugin(ScrollTrigger);

interface TheaterAct {
  index: number;
  code: string;
  title: string;
  mascotSrc: string;
  mascotPng: string;
  mascotAlt: string;
  stageHeadline: string;
  compileBadge: string;
  sealLabel: string;
}

const THEATER_ACTS: TheaterAct[] = [
  {
    index: 0,
    code: "ACT 01",
    title: "Scan public repo signals",
    mascotSrc: "./mascot/mascot-scan.webp",
    mascotPng: "./mascot/mascot-scan.png",
    mascotAlt: "Ember WarmKnock mascot inspecting startup repository signals",
    stageHeadline: "Matches your CV systems work to open issues with 0 competing PRs",
    compileBadge: "4 repo signals matched",
    sealLabel: "0 open PRs",
  },
  {
    index: 1,
    code: "ACT 02",
    title: "Compile 78ms Typst PDF",
    mascotSrc: "./mascot/mascot-stamp.webp",
    mascotPng: "./mascot/mascot-stamp.png",
    mascotAlt: "Ember WarmKnock mascot stamping a 1-page Typst brief",
    stageHeadline: "Renders a 1-page vector architecture note locally in 78ms",
    compileBadge: "Typst · 78ms · 46 KB",
    sealLabel: "1-Page Brief Sealed",
  },
  {
    index: 2,
    code: "ACT 03",
    title: "Stage Gmail draft safely",
    mascotSrc: "./mascot/mascot-deliver.webp",
    mascotPng: "./mascot/mascot-deliver.png",
    mascotAlt: "Ember WarmKnock mascot holding a draft-only outreach envelope",
    stageHeadline: "Creates a plain-text 76-word Gmail draft for manual human send",
    compileBadge: "0 lint warnings · 76w",
    sealLabel: "Draft-Only Lock",
  },
];

interface MiniBriefSpec {
  id: PdfThemeId;
  kicker: string;
  label: string;
  title: string;
  stamp: string;
  nodes: [
    { top: string; sub: string },
    { top: string; sub: string },
    { top: string; sub: string }
  ];
  beforeLabel: string;
  beforeVal: string;
  beforePct: number;
  afterLabel: string;
  afterVal: string;
  afterPct: number;
  footnote: string;
}

const MINI_BRIEFS: MiniBriefSpec[] = [
  {
    id: "linear_minimal",
    kicker: "THEME · LINEAR MINIMAL",
    label: "Linear Minimal",
    title: "Pipelined WAL Frame Batching Over 120ms RTT",
    stamp: "46 KB · 1 Page",
    nodes: [
      { top: "Replica Edge", sub: "Bengaluru · 120ms" },
      { top: "4x Window Pipe", sub: "256-page flight" },
      { top: "libSQL Primary", sub: "Single-RTT ack" },
    ],
    beforeLabel: "Serial 64p",
    beforeVal: "1,900ms",
    beforePct: 92,
    afterLabel: "4-Batch Pipe",
    afterVal: "610ms",
    afterPct: 31,
    footnote: "Reproduced on libsql#819 · Rust prototype + flamegraph attached",
  },
  {
    id: "stripe_rfc",
    kicker: "THEME · STRIPE RFC",
    label: "Stripe RFC",
    title: "Chunked IndexedDB Compaction on Cold Wake",
    stamp: "49 KB · 1 Page",
    nodes: [
      { top: "Offline Delta", sub: "40k issue cursor" },
      { top: "Worker Slice", sub: "4ms budget/tick" },
      { top: "UI Main Thread", sub: "<7ms p99 input" },
    ],
    beforeLabel: "Sync Merge",
    beforeVal: "140ms",
    beforePct: 88,
    afterLabel: "Worker Slice",
    afterVal: "6.4ms",
    afterPct: 18,
    footnote: "Trade-off section + rollback guardrails in two-column RFC layout",
  },
  {
    id: "academic_systems",
    kicker: "THEME · ACADEMIC SYSTEMS",
    label: "Academic Systems",
    title: "Bounded Session-Replay Flush Watermarks",
    stamp: "52 KB · 1 Page",
    nodes: [
      { top: "Burst Stream", sub: "500 active tabs" },
      { top: "Byte Watermark", sub: "256 KB ring cap" },
      { top: "ClickHouse Sink", sub: "Zero OOM spikes" },
    ],
    beforeLabel: "Unbounded",
    beforeVal: "1.48 GB",
    beforePct: 90,
    afterLabel: "Ring Capped",
    afterVal: "910 MB",
    afterPct: 54,
    footnote: "Methodology + memory trace plotted from posthog#24108 repro",
  },
  {
    id: "arch_matrix",
    kicker: "THEME · ARCH MATRIX",
    label: "Arch Matrix",
    title: "Shared Read-Only V8 Bytecode Warm Cache",
    stamp: "44 KB · 1 Page",
    nodes: [
      { top: "Keystroke Wake", sub: "18 TS extensions" },
      { top: "Mmap Snapshot", sub: "Pre-parsed AST" },
      { top: "First Render", sub: "28ms cold paint" },
    ],
    beforeLabel: "Cold Parse",
    beforeVal: "95ms",
    beforePct: 86,
    afterLabel: "Warm Mmap",
    afterVal: "28ms",
    afterPct: 26,
    footnote: "Failure-mode matrix covering ABI mismatch and cache invalidation",
  },
];

interface LiveMotionTheaterProps {
  selectedDomain: string;
  repoSlug: string;
}

export const LiveMotionTheater: React.FC<LiveMotionTheaterProps> = ({
  selectedDomain,
  repoSlug,
}) => {
  const sectionRef = useRef<HTMLElement | null>(null);
  const progressRefs = useRef<(HTMLDivElement | null)[]>([]);
  const wirePathRef = useRef<SVGPathElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [activeAct, setActiveAct] = useState<number>(() => {
    if (typeof window === "undefined") return 0;
    const raw = Number(new URLSearchParams(window.location.search).get("act"));
    return raw === 1 || raw === 2 ? raw : 0;
  });
  const [activeBriefIdx, setActiveBriefIdx] = useState<number>(0);
  const [paused, setPaused] = useState<boolean>(false);
  const [hoverPaused, setHoverPaused] = useState<boolean>(false);
  const [inView, setInView] = useState<boolean>(true);
  const [copiedCmd, setCopiedCmd] = useState<boolean>(false);

  const commands = useMemo(
    () => [
      { id: "skill", label: "Agent Skill", cmd: `npx skills add ${repoSlug}` },
      { id: "cli", label: "PyPI CLI", cmd: "uv tool install warmknock" },
      { id: "mcp", label: "MCP Server", cmd: "uvx --from warmknock warmknock-mcp" },
    ],
    [repoSlug]
  );

  const matchedCompany = useMemo(() => {
    const clean = selectedDomain.trim().toLowerCase();
    return (
      DEMO_COMPANIES.find((c) => clean.includes(c.domain) || c.domain.includes(clean)) ||
      DEMO_COMPANIES[0]
    );
  }, [selectedDomain]);

  // Sync brief card when user picks a startup chip in Hero
  useEffect(() => {
    const idx = MINI_BRIEFS.findIndex((b) => b.id === matchedCompany.theme);
    if (idx >= 0) setActiveBriefIdx(idx);
  }, [matchedCompany.theme]);

  // Pause autoplay when scrolled offscreen
  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(
      ([entry]) => setInView(entry.isIntersecting),
      { threshold: 0.18 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  // Self-playing GSAP per-act progress bar & auto-advance (~3.8s per act)
  useEffect(() => {
    progressRefs.current.forEach((bar, i) => {
      if (!bar) return;
      gsap.killTweensOf(bar);
      gsap.set(bar, { scaleX: i < activeAct ? 1 : 0 });
    });

    if (wirePathRef.current && !reducedMotion) {
      gsap.fromTo(
        wirePathRef.current,
        { strokeDashoffset: 1 },
        { strokeDashoffset: 0, duration: 0.75, ease: "power3.out" }
      );
    }

    if (reducedMotion || freezeSeconds !== null || paused || hoverPaused || !inView) {
      const currentBar = progressRefs.current[activeAct];
      if (currentBar) gsap.set(currentBar, { scaleX: 0.65 });
      return;
    }

    const currentBar = progressRefs.current[activeAct];
    if (!currentBar) return;

    const tween = gsap.fromTo(
      currentBar,
      { scaleX: 0 },
      {
        scaleX: 1,
        duration: 3.8,
        ease: "none",
        onComplete: () => {
          setActiveAct((prev) => {
            const next = (prev + 1) % THEATER_ACTS.length;
            setActiveBriefIdx((bPrev) => (bPrev + 1) % MINI_BRIEFS.length);
            return next;
          });
        },
      }
    );

    return () => {
      tween.kill();
    };
  }, [activeAct, paused, hoverPaused, inView, reducedMotion, freezeSeconds]);

  const currentAct = THEATER_ACTS[activeAct];
  const currentCmd = commands[activeAct % commands.length];

  const handleCopyCommand = () => {
    navigator.clipboard?.writeText(currentCmd.cmd).catch(() => {});
    setCopiedCmd(true);
    setTimeout(() => setCopiedCmd(false), 1400);
  };

  return (
    <section
      id="live-brief"
      ref={sectionRef}
      className="wk-theater-section"
      aria-label="Self-playing WarmKnock workflow preview"
    >
      <div className="wk-container">
        <div className="wk-theater-header">
          <div>
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              Live Motion Preview · Zero Clicks Needed
            </span>
            <SplitHeadline
              as="h2"
              className="wk-section-title"
              ariaLabel="Watch one domain turn into a proof-backed brief."
            >
              <SplitLine>
                Watch one domain turn into a <em>proof-backed brief.</em>
              </SplitLine>
            </SplitHeadline>
            <p className="wk-section-sub">
              Every stage runs locally on your machine: public issue triage, 78ms Typst vector
              rendering, and draft-only Gmail staging.
            </p>
          </div>

          <div
            className="wk-act-pills"
            role="tablist"
            aria-label="Workflow stages"
            onMouseEnter={() => setHoverPaused(true)}
            onMouseLeave={() => setHoverPaused(false)}
          >
            {THEATER_ACTS.map((act, idx) => (
              <button
                key={act.code}
                type="button"
                role="tab"
                aria-selected={activeAct === idx}
                className={`wk-act-pill ${activeAct === idx ? "is-active" : ""}`}
                onClick={() => {
                  setActiveAct(idx);
                  setActiveBriefIdx(idx % MINI_BRIEFS.length);
                }}
              >
                <div className="wk-act-pill-top">
                  <span>{act.code}</span>
                  <span>{activeAct === idx ? (paused ? "Paused" : "Playing") : "0" + (idx + 1)}</span>
                </div>
                <div className="wk-act-pill-title">{act.title}</div>
                <div className="wk-act-progress-track" aria-hidden="true">
                  <div
                    ref={(el) => {
                      progressRefs.current[idx] = el;
                    }}
                    className="wk-act-progress-fill"
                  />
                </div>
              </button>
            ))}
          </div>
        </div>

        <div
          className="wk-theater-stage"
          onMouseEnter={() => setHoverPaused(true)}
          onMouseLeave={() => setHoverPaused(false)}
        >
          <div className="wk-theater-grid">
            {/* Left Stage: Soft Roasted-Mocha Pipeline & Ember Mascot */}
            <div className="wk-theater-left">
              <div className="wk-stage-bar">
                <span className="wk-stage-company-badge">
                  <img
                    src={matchedCompany.logo || "./logos/turso.svg"}
                    alt=""
                    width={20}
                    height={20}
                    loading="eager"
                    decoding="sync"
                  />
                  <span>
                    {matchedCompany.company_name} · {matchedCompany.domain}
                  </span>
                </span>

                <button
                  type="button"
                  className="wk-pause-btn"
                  onClick={() => setPaused((p) => !p)}
                  aria-pressed={paused}
                >
                  {paused ? "▶ Resume reel" : "❚❚ Pause reel"}
                </button>
              </div>

              <div className="wk-mascot-actor-row">
                <div className="wk-mascot-actor-frame">
                  {THEATER_ACTS.map((act, idx) => (
                    <picture key={act.code}>
                      <source srcSet={act.mascotSrc} type="image/webp" />
                      <img
                        src={act.mascotPng}
                        alt={act.mascotAlt}
                        width={116}
                        height={116}
                        loading="eager"
                        decoding="sync"
                        className={`wk-mascot-actor-img ${activeAct === idx ? "is-active" : ""}`}
                      />
                    </picture>
                  ))}
                </div>

                <div>
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontSize: 11,
                      color: "#F8CE97",
                      letterSpacing: "0.04em",
                      textTransform: "uppercase",
                      marginBottom: 4,
                    }}
                  >
                    {currentAct.code} · {currentAct.title}
                  </div>
                  <div
                    style={{
                      fontFamily: "var(--font-serif)",
                      fontSize: "1.45rem",
                      lineHeight: 1.16,
                      color: "var(--wk-mocha-ink)",
                    }}
                  >
                    {currentAct.stageHeadline}
                  </div>
                </div>
              </div>

              <div className="wk-signal-stack">
                <div className="wk-signal-node">
                  <span>{matchedCompany.top_signal}</span>
                  <span className="wk-signal-tag">GitHub Signal</span>
                </div>
                <div className="wk-signal-node">
                  <span>{matchedCompany.note}</span>
                  <span className="wk-signal-tag">CV Proof Match</span>
                </div>
              </div>

              <div className="wk-pipeline-wire">
                <span className="wk-dial-pill">{currentAct.compileBadge}</span>
                <svg
                  viewBox="0 0 120 20"
                  style={{ flex: 1, height: 18, minWidth: 44 }}
                  fill="none"
                  aria-hidden="true"
                >
                  <path
                    d="M2 10 H118"
                    stroke="rgba(255,244,230,0.18)"
                    strokeWidth="2"
                    strokeDasharray="4 4"
                  />
                  <path
                    ref={wirePathRef}
                    d="M2 10 C38 2, 82 18, 118 10"
                    stroke="#D9822B"
                    strokeWidth="2.6"
                    strokeLinecap="round"
                    pathLength={1}
                    strokeDasharray={1}
                    strokeDashoffset={0}
                  />
                </svg>
                <span className="wk-wax-seal-pill">✦ {currentAct.sealLabel}</span>
              </div>
            </div>

            {/* Right Stage: 3D-Fanned Visual 1-Page Engineering Briefs */}
            <div className="wk-theater-right">
              <div className="wk-brief-tabs">
                <span
                  style={{
                    fontFamily: "var(--font-mono)",
                    fontSize: 11,
                    color: "var(--wk-ink-muted)",
                    textTransform: "uppercase",
                    letterSpacing: "0.04em",
                  }}
                >
                  4 Built-In Typst Brief Themes
                </span>
                <div className="wk-brief-theme-pills">
                  {MINI_BRIEFS.map((b, idx) => (
                    <button
                      key={b.id}
                      type="button"
                      className={`wk-brief-theme-btn ${activeBriefIdx === idx ? "is-active" : ""}`}
                      onClick={() => setActiveBriefIdx(idx)}
                    >
                      {b.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="wk-brief-fan-stage">
                {MINI_BRIEFS.map((sheet, idx) => {
                  const rel = (idx - activeBriefIdx + MINI_BRIEFS.length) % MINI_BRIEFS.length;
                  let transform = "translate3d(0px, 0px, 0px) rotate(0deg) scale(1)";
                  let zIndex = 4;
                  let opacity = 1;

                  if (rel === 1) {
                    transform = "translate3d(20px, -14px, -40px) rotate(2.4deg) scale(0.95)";
                    zIndex = 3;
                    opacity = 0.72;
                  } else if (rel === 2) {
                    transform = "translate3d(-18px, -24px, -80px) rotate(-2.2deg) scale(0.91)";
                    zIndex = 2;
                    opacity = 0.46;
                  } else if (rel === 3) {
                    transform = "translate3d(10px, 16px, -110px) rotate(1.4deg) scale(0.88)";
                    zIndex = 1;
                    opacity = 0.25;
                  }

                  return (
                    <article
                      key={sheet.id}
                      className="wk-mini-sheet"
                      style={{ transform, zIndex, opacity }}
                      onClick={() => setActiveBriefIdx(idx)}
                      aria-hidden={rel !== 0}
                    >
                      <div className="wk-mini-sheet-head">
                        <div>
                          <div className="wk-mini-kicker">{sheet.kicker}</div>
                          <div className="wk-mini-title">{sheet.title}</div>
                        </div>
                        <span className="wk-mini-stamp">{sheet.stamp}</span>
                      </div>

                      <div className="wk-mini-arch-row">
                        {sheet.nodes.map((n) => (
                          <div key={n.top} className="wk-mini-node">
                            <strong>{n.top}</strong>
                            <span>{n.sub}</span>
                          </div>
                        ))}
                      </div>

                      <div className="wk-mini-bars">
                        <div className="wk-mini-bar-row">
                          <span style={{ color: "var(--wk-ink-soft)" }}>{sheet.beforeLabel}</span>
                          <div className="wk-mini-bar-track">
                            <div
                              className="wk-mini-bar-fill"
                              style={{
                                width: `${sheet.beforePct}%`,
                                background: "var(--wk-coral)",
                              }}
                            />
                          </div>
                          <span style={{ textAlign: "right", color: "var(--wk-ink-soft)" }}>
                            {sheet.beforeVal}
                          </span>
                        </div>

                        <div className="wk-mini-bar-row">
                          <span style={{ fontWeight: 600, color: "var(--wk-terracotta-deep)" }}>
                            {sheet.afterLabel}
                          </span>
                          <div className="wk-mini-bar-track">
                            <div
                              className="wk-mini-bar-fill"
                              style={{
                                width: `${sheet.afterPct}%`,
                                background: "var(--wk-amber)",
                              }}
                            />
                          </div>
                          <span
                            style={{
                              textAlign: "right",
                              fontWeight: 700,
                              color: "var(--wk-amber-ink)",
                            }}
                          >
                            {sheet.afterVal}
                          </span>
                        </div>
                      </div>

                      <div
                        style={{
                          marginTop: 10,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 8,
                          fontFamily: "var(--font-mono)",
                          fontSize: 10.5,
                          color: "var(--wk-ink-muted)",
                        }}
                      >
                        <span>{sheet.footnote}</span>
                      </div>
                    </article>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Bottom Warm Roasted-Walnut Command Ribbon */}
          <div className="wk-command-ribbon">
            <div className="wk-cmd-switches" role="group" aria-label="Install mode">
              {commands.map((item, idx) => (
                <button
                  key={item.id}
                  type="button"
                  className={`wk-cmd-switch ${activeAct % commands.length === idx ? "is-active" : ""}`}
                  onClick={() => setActiveAct(idx)}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <code className="wk-cmd-code">$ {currentCmd.cmd}</code>

            <Magnetic strength={0.18} cursorLabel="Copy">
              <button type="button" className="wk-copy-keycap" onClick={handleCopyCommand}>
                <span>{copiedCmd ? "✓ Copied" : "Copy command"}</span>
              </button>
            </Magnetic>
          </div>
        </div>
      </div>
    </section>
  );
};
