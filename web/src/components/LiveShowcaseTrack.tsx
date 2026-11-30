import React, { useEffect, useMemo, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { MotionCopyButton } from "./MotionCopyButton";
import { useMotion } from "../motion/MotionContext";
import { PdfThemeId } from "../lib/studioApi";

gsap.registerPlugin(ScrollTrigger);

interface BriefShowcaseCard {
  id: string;
  domain: string;
  companyName: string;
  logo: string;
  themeId: PdfThemeId;
  themeLabel: string;
  playbookLabel: string;
  wordBudget: string;
  title: string;
  stamp: string;
  signal: string;
  nodes: [{ top: string; sub: string }, { top: string; sub: string }, { top: string; sub: string }];
  beforeLabel: string;
  beforeVal: string;
  beforePct: number;
  afterLabel: string;
  afterVal: string;
  afterPct: number;
  footnote: string;
}

const SHOWCASE_CARDS: BriefShowcaseCard[] = [
  {
    id: "turso",
    domain: "turso.tech",
    companyName: "Turso",
    logo: "./logos/turso.svg",
    themeId: "linear_minimal",
    themeLabel: "Linear Minimal",
    playbookLabel: "Engineering Internship",
    wordBudget: "65 to 90 words",
    title: "Pipelined WAL Frame Batching Over 120ms RTT",
    stamp: "46 KB · 78ms",
    signal: "libsql#819 · 0 open PRs",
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
    footnote: "Rust WAL shipping prototype + flamegraph compiled into 1 vector page",
  },
  {
    id: "linear",
    domain: "linear.app",
    companyName: "Linear",
    logo: "./logos/linear.svg",
    themeId: "stripe_rfc",
    themeLabel: "Stripe RFC",
    playbookLabel: "Engineering Internship",
    wordBudget: "65 to 90 words",
    title: "Chunked IndexedDB Compaction on Cold Tab Wake",
    stamp: "49 KB · 1 Page",
    signal: "linear-sdk#312 · 0 open PRs",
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
    footnote: "Two-column RFC brief with trade-offs and rollback guardrails",
  },
  {
    id: "posthog",
    domain: "posthog.com",
    companyName: "PostHog",
    logo: "./logos/posthog.svg",
    themeId: "academic_systems",
    themeLabel: "Academic Systems",
    playbookLabel: "OSS First PR",
    wordBudget: "60 to 85 words",
    title: "Bounded Session-Replay Flush Watermarks",
    stamp: "52 KB · 1 Page",
    signal: "posthog#24108 · 0 open PRs",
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
    footnote: "Local test reproduction + transparent tool disclosure for maintainers",
  },
  {
    id: "raycast",
    domain: "raycast.com",
    companyName: "Raycast",
    logo: "./logos/raycast.svg",
    themeId: "arch_matrix",
    themeLabel: "Arch Matrix",
    playbookLabel: "Scoped Freelance Audit",
    wordBudget: "70 to 95 words",
    title: "Shared Read-Only V8 Bytecode Warm Cache",
    stamp: "44 KB · 1 Page",
    signal: "extensions#14902 · 0 open PRs",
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
    footnote: "Weekend audit scope covering ABI mismatch and cache invalidation",
  },
  {
    id: "workshop",
    domain: "cloudflare.com",
    companyName: "Builder Lab",
    logo: "./logos/cloudflare.svg",
    themeId: "stripe_rfc",
    themeLabel: "Stripe RFC",
    playbookLabel: "Hackathon & Lab Sponsor",
    wordBudget: "70 to 95 words",
    title: "60-Builder Systems Lab on Edge Durable State",
    stamp: "47 KB · 1 Page",
    signal: "workers-sdk · DevRel release",
    nodes: [
      { top: "60 Builders", sub: "Hands-on CLI lab" },
      { top: "Live Starter", sub: "Zero-mock repo" },
      { top: "Feedback Log", sub: "Friction report" },
    ],
    beforeLabel: "Cold Deck",
    beforeVal: "0 PRs",
    beforePct: 82,
    afterLabel: "Lab Brief",
    afterVal: "12 PRs",
    afterPct: 30,
    footnote: "Pairs new SDK changelog launches with concrete student builder labs",
  },
];

const STAGE_REEL = [
  {
    code: "ACT 01",
    label: "Scan 0-PR repo signals",
    mascotWebp: "./mascot/mascot-scan.webp",
    mascotPng: "./mascot/mascot-scan.png",
  },
  {
    code: "ACT 02",
    label: "Compile 78ms Typst PDF",
    mascotWebp: "./mascot/mascot-stamp.webp",
    mascotPng: "./mascot/mascot-stamp.png",
  },
  {
    code: "ACT 03",
    label: "Stage draft-only Gmail",
    mascotWebp: "./mascot/mascot-deliver.webp",
    mascotPng: "./mascot/mascot-deliver.png",
  },
];

interface LiveShowcaseTrackProps {
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  repoSlug: string;
  liveStudio: boolean;
}

export const LiveShowcaseTrack: React.FC<LiveShowcaseTrackProps> = ({
  selectedDomain,
  onSelectDomain,
  repoSlug,
  liveStudio,
}) => {
  const outerRef = useRef<HTMLElement | null>(null);
  const pinWrapRef = useRef<HTMLDivElement | null>(null);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const horizFillRef = useRef<HTMLDivElement | null>(null);
  const terminalBoxRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [scrolledIdx, setScrolledIdx] = useState<number>(0);
  const [actIdx, setActIdx] = useState<number>(0);
  const [cmdMode, setCmdMode] = useState<number>(0);

  const commands = useMemo(
    () => [
      { id: "skill", label: "Agent Skill ($0 keys)", cmd: `npx skills add ${repoSlug}` },
      { id: "cli", label: "PyPI CLI", cmd: "uv tool install warmknock" },
      { id: "mcp", label: "7-Tool MCP", cmd: "uvx --from warmknock warmknock-mcp" },
    ],
    [repoSlug]
  );

  // Self-playing 3-act Ember stage pulse inside the showcase header
  useEffect(() => {
    if (reducedMotion || freezeSeconds !== null) return;
    const timer = window.setInterval(() => {
      setActIdx((prev) => (prev + 1) % STAGE_REEL.length);
    }, 3400);
    return () => window.clearInterval(timer);
  }, [reducedMotion, freezeSeconds]);

  // Desktop (>= 900px) Pinned Horizontal Scroll-Scrubbed Track
  useEffect(() => {
    const pinWrap = pinWrapRef.current;
    const track = trackRef.current;
    if (!pinWrap || !track || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia();

      mm.add("(min-width: 900px)", () => {
        const getMaxShift = () => Math.max(0, track.scrollWidth - pinWrap.clientWidth);

        const tl = gsap.timeline({
          scrollTrigger: {
            trigger: pinWrap,
            start: "top top",
            end: () => `+=${Math.round(getMaxShift() * 1.06)}`,
            pin: true,
            pinSpacing: true,
            anticipatePin: 1,
            scrub: 0.55,
            refreshPriority: 30,
            invalidateOnRefresh: true,
            onUpdate: (self) => {
              if (horizFillRef.current) {
                gsap.set(horizFillRef.current, { scaleX: self.progress });
              }
              const nextCard = Math.min(5, Math.floor(self.progress * 6));
              setScrolledIdx((prev) => (prev === nextCard ? prev : nextCard));
            },
          },
        });

        tl.to(track, {
          x: () => -getMaxShift(),
          ease: "none",
          force3D: true,
        });

        return () => {
          gsap.set(track, { clearProps: "transform" });
        };
      });
    }, outerRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  const cleanSelected = selectedDomain.trim().toLowerCase();
  const currentAct = STAGE_REEL[actIdx];
  const currentCmd = commands[cmdMode];

  return (
    <section
      id="showcase"
      ref={outerRef}
      className="wk-showcase-outer"
      aria-label="1-page Typst briefs and playbooks"
    >
      <div ref={pinWrapRef} className="wk-showcase-pin">
        <div className="wk-container wk-showcase-top">
          <div className="wk-showcase-heading-col">
            <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <span className="wk-eyebrow">
                <span className="wk-eyebrow-dot" />
                1-Page Typst Briefs &amp; Playbooks
              </span>
              <span className="wk-showcase-counter">
                0{scrolledIdx + 1} / 06
              </span>
            </div>

            <h2 className="wk-showcase-title">
              Proof tailored to how <em>engineers read.</em>
            </h2>

            <div className="wk-showcase-scrub-rail" aria-hidden="true">
              <div ref={horizFillRef} className="wk-showcase-scrub-fill" />
            </div>
          </div>

          <div className="wk-showcase-controls-col">
            <div className="wk-ember-act-pill" onClick={() => setActIdx((p) => (p + 1) % 3)}>
              <span className="wk-mascot-glow">
                <picture key={currentAct.mascotWebp}>
                  <source srcSet={currentAct.mascotWebp} type="image/webp" />
                  <img
                    src={currentAct.mascotPng}
                    alt="Ember WarmKnock stage mascot"
                    width={42}
                    height={42}
                    loading="eager"
                    decoding="sync"
                  />
                </picture>
              </span>
              <div>
                <div className="wk-ember-act-code">{currentAct.code} · LIVE PIPELINE</div>
                <div className="wk-ember-act-label">{currentAct.label}</div>
              </div>
            </div>

            <div className="wk-showcase-filter-pills" role="group" aria-label="Highlight startup brief">
              {SHOWCASE_CARDS.slice(0, 4).map((c) => {
                const isSelected = cleanSelected.includes(c.domain) || c.domain.includes(cleanSelected);
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`wk-target-chip ${isSelected ? "is-active" : ""}`}
                    onClick={() => onSelectDomain(c.domain)}
                  >
                    <img
                      src={c.logo}
                      alt=""
                      width={15}
                      height={15}
                      loading="eager"
                      decoding="sync"
                    />
                    <span>{c.domain}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className="wk-showcase-viewport">
          <div ref={trackRef} className="wk-showcase-track" data-horizontal-track>
            {SHOWCASE_CARDS.map((card, idx) => {
              const isFocused =
                Boolean(cleanSelected) &&
                (cleanSelected.includes(card.domain) || card.domain.includes(cleanSelected));
              return (
                <article
                  key={card.id}
                  className={`wk-showcase-card ${isFocused ? "is-focused" : ""}`}
                  data-showcase-card
                  onClick={() => onSelectDomain(card.domain)}
                >
                  <div>
                    <div className="wk-sc-card-meta">
                      <span className="wk-sc-company">
                        <img
                          src={card.logo}
                          alt=""
                          width={20}
                          height={20}
                          loading="eager"
                          decoding="sync"
                        />
                        <span>{card.companyName}</span>
                        <span className="wk-sc-num">0{idx + 1}</span>
                      </span>
                      <span className="wk-mini-stamp">{card.stamp}</span>
                    </div>

                    <div className="wk-sc-playbook-row">
                      <span>{card.playbookLabel}</span>
                      <span>·</span>
                      <span>{card.themeLabel}</span>
                      <span>·</span>
                      <span>{card.wordBudget}</span>
                    </div>

                    <h3 className="wk-sc-title">{card.title}</h3>

                    <div className="wk-mini-arch-row">
                      {card.nodes.map((n) => (
                        <div key={n.top} className="wk-mini-node">
                          <strong>{n.top}</strong>
                          <span>{n.sub}</span>
                        </div>
                      ))}
                    </div>

                    <div className="wk-mini-bars">
                      <div className="wk-mini-bar-row">
                        <span style={{ color: "var(--wk-ink-soft)" }}>{card.beforeLabel}</span>
                        <div className="wk-mini-bar-track">
                          <div
                            className="wk-mini-bar-fill"
                            style={{ width: `${card.beforePct}%`, background: "var(--wk-coral)" }}
                          />
                        </div>
                        <span style={{ textAlign: "right", color: "var(--wk-ink-soft)" }}>
                          {card.beforeVal}
                        </span>
                      </div>

                      <div className="wk-mini-bar-row">
                        <span style={{ fontWeight: 600, color: "var(--wk-terracotta-deep)" }}>
                          {card.afterLabel}
                        </span>
                        <div className="wk-mini-bar-track">
                          <div
                            className="wk-mini-bar-fill"
                            style={{ width: `${card.afterPct}%`, background: "var(--wk-amber)" }}
                          />
                        </div>
                        <span
                          style={{
                            textAlign: "right",
                            fontWeight: 700,
                            color: "var(--wk-amber-ink)",
                          }}
                        >
                          {card.afterVal}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="wk-sc-footer">
                    <div>
                      <div className="wk-sc-signal">{card.signal}</div>
                      <div className="wk-sc-foot-note">{card.footnote}</div>
                    </div>
                    {liveStudio ? (
                      <a
                        href={`./api/pdf/${encodeURIComponent(card.domain)}?theme=${card.themeId}`}
                        target="_blank"
                        rel="noreferrer"
                        className="wk-sc-pdf-link"
                        onClick={(e) => e.stopPropagation()}
                      >
                        PDF ↗
                      </a>
                    ) : null}
                  </div>
                </article>
              );
            })}

            {/* Card 06 — Run Anywhere Interactive CLI / MCP / Agent Skill Card */}
            <article className="wk-showcase-card wk-showcase-card-dark" data-showcase-card>
              <div>
                <div className="wk-sc-card-meta">
                  <span className="wk-sc-company" style={{ color: "var(--wk-mocha-ink)" }}>
                    <picture>
                      <source srcSet="./mascot/mascot-stamp.webp" type="image/webp" />
                      <img
                        src="./mascot/mascot-stamp.png"
                        alt="Ember"
                        width={26}
                        height={26}
                        loading="lazy"
                        decoding="async"
                      />
                    </picture>
                    <span>Run Anywhere Locally</span>
                    <span className="wk-sc-num" style={{ color: "#FAD29E" }}>
                      06
                    </span>
                  </span>
                  <span className="wk-dial-pill">MIT · Offline</span>
                </div>

                <h3 className="wk-sc-title" style={{ color: "var(--wk-mocha-ink)", marginTop: 10 }}>
                  Drop into your terminal or coding agent in 10 seconds
                </h3>

                <p className="wk-sc-dark-desc">
                  Use your existing Claude Code, Cursor, Codex, or Gemini CLI session with $0 in
                  extra API keys, or run the standalone Python CLI with local SQLite WAL storage.
                </p>

                <div className="wk-cmd-switches" role="group" aria-label="Install mode">
                  {commands.map((item, idx) => (
                    <button
                      key={item.id}
                      type="button"
                      className={`wk-cmd-switch ${cmdMode === idx ? "is-active" : ""}`}
                      onClick={() => setCmdMode(idx)}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>

                <div
                  ref={terminalBoxRef}
                  className="wk-sc-terminal-box wk-showcase-cmd-bar wk-cmd-shimmer-host"
                >
                  <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
                  <code className="wk-cmd-code" data-shimmer-code>
                    $ {currentCmd.cmd}
                  </code>
                  <MotionCopyButton
                    text={currentCmd.cmd}
                    variant="mocha"
                    size="sm"
                    shimmerTargetRef={terminalBoxRef}
                    ariaLabel="Copy install command"
                  />
                </div>
              </div>

              <div className="wk-sc-agent-logos">
                <span className="wk-sc-agent-chip">
                  <img src="./logos/claude.svg" alt="" width={16} height={16} />
                  Claude Code
                </span>
                <span className="wk-sc-agent-chip">
                  <img src="./logos/cursor.svg" alt="" width={16} height={16} />
                  Cursor MCP
                </span>
                <span className="wk-sc-agent-chip">
                  <img src="./logos/github.svg" alt="" width={16} height={16} />
                  0-PR Triage
                </span>
                <span className="wk-sc-agent-chip">
                  <img src="./logos/gmail.svg" alt="" width={16} height={16} />
                  Gmail Drafts
                </span>
              </div>
            </article>
          </div>
        </div>
      </div>
    </section>
  );
};
