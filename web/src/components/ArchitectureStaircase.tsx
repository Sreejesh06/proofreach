import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

interface HoodCardSpec {
  num: string;
  tag: string;
  title: string;
  detail: string;
  metric: string;
}

const HOOD_CARDS: HoodCardSpec[] = [
  {
    num: "01",
    tag: "SKILL.MD & MCP",
    title: "$0 Extra Keys",
    detail:
      "Plugs into Claude Code, Cursor, Codex, and Gemini CLI over stdio MCP using your active agent.",
    metric: "7 tools",
  },
  {
    num: "02",
    tag: "NET & CV GUARD",
    title: "SSRF & Allowlist",
    detail:
      "Indexes shipped work from your PDF resume once and blocks loopback, link-local, and private IPs.",
    metric: "DNS-safe",
  },
  {
    num: "03",
    tag: "REPO TRIAGE",
    title: "0-PR Scanner",
    detail:
      "Queries public GitHub issues and Show HN launches, skipping tickets with competing pull requests.",
    metric: "0 PRs",
  },
  {
    num: "04",
    tag: "VECTOR PDF",
    title: "78ms Typst Brief",
    detail:
      "Compiles 1-page vector PDFs offline with bundled SIL OFL fonts and single-page overflow checks.",
    metric: "78ms",
  },
  {
    num: "05",
    tag: "PROSE HYGIENE",
    title: "O(N) Style Check",
    detail:
      "Flags filler cliches, binary contrasts, and em-dash clutter in 0.2ms without rewriting your voice.",
    metric: "19 rules",
  },
  {
    num: "06",
    tag: "AST INVARIANT",
    title: "Draft-Only Lock",
    detail:
      "Stages plain-text Gmail drafts with a 15/day cap. Zero background auto-send codepaths exist.",
    metric: "0 sent",
  },
];

export const ArchitectureStaircase: React.FC = () => {
  const trackRef = useRef<HTMLElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [activeCount, setActiveCount] = useState<number>(1);

  useEffect(() => {
    const track = trackRef.current;
    const stage = stageRef.current;
    const canvas = canvasRef.current;
    if (!track || !stage || !canvas || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia();

      mm.add("(min-width: 900px)", () => {
        const cards = gsap.utils.toArray<HTMLElement>("[data-hood-card]", canvas);
        if (!cards.length) return;

        const computeStep = () => {
          const cardW = cards[0].offsetWidth || 204;
          const cardH = cards[0].offsetHeight || 190;
          const innerW = Math.max(320, canvas.clientWidth - 56 - cardW);
          const innerH = Math.max(180, canvas.clientHeight - cardH - 24);
          return {
            stepX: innerW / Math.max(1, cards.length - 1),
            stepY: Math.min(78, innerH / Math.max(1, cards.length - 1)),
          };
        };

        const tl = gsap.timeline({
          scrollTrigger: {
            trigger: track,
            start: "top top",
            end: "bottom bottom",
            scrub: 0.45,
            refreshPriority: 10,
            invalidateOnRefresh: true,
            onUpdate: (self) => {
              stage.style.setProperty("--progress", self.progress.toFixed(4));
              const count = Math.min(6, Math.max(1, Math.ceil(self.progress * 6)));
              setActiveCount((prev) => (prev === count ? prev : count));
            },
          },
        });

        cards.forEach((card, i) => {
          const startAt = i * 0.135;
          tl.fromTo(
            card,
            {
              x: () => computeStep().stepX * i - (i === 0 ? 12 : 44),
              y: () => computeStep().stepY * i + (i === 0 ? 28 : 126),
              scale: i === 0 ? 0.97 : 0.9,
              rotation: i === 0 ? -1 : -3,
              autoAlpha: i === 0 ? 0.86 : 0,
            },
            {
              x: () => computeStep().stepX * i,
              y: () => computeStep().stepY * i,
              scale: 1,
              rotation: 0,
              autoAlpha: 1,
              duration: 0.24,
              ease: "power2.out",
            },
            startAt
          );
        });

        // Hold 0.92 -> 1.00 with all 6 cards locked in crisp diagonal staircase
        tl.to({}, { duration: 0.08 }, 0.92);

        return () => {
          stage.style.removeProperty("--progress");
          gsap.set(cards, { clearProps: "all" });
        };
      });

      mm.add("(max-width: 899px)", () => {
        const cards = gsap.utils.toArray<HTMLElement>("[data-hood-card]", canvas);
        cards.forEach((card) => {
          gsap.fromTo(
            card,
            { y: 24, autoAlpha: 0.4 },
            {
              y: 0,
              autoAlpha: 1,
              ease: "none",
              scrollTrigger: {
                trigger: card,
                start: "top 93%",
                end: "top 66%",
                scrub: 0.35,
              },
            }
          );
        });
      });
    }, trackRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  return (
    <section
      id="architecture"
      ref={trackRef}
      className="wk-hood-track"
      aria-label="Local-first WarmKnock architecture"
    >
      <div
        ref={stageRef}
        className="wk-hood-stage"
        style={{ "--progress": 0 } as React.CSSProperties}
      >
        <div ref={canvasRef} className="wk-hood-canvas">
          <div className="wk-hood-header">
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              Local-First Architecture · 0{activeCount} / 06
            </span>
            <h2 className="wk-hood-title">
              Under the <em>hood.</em>
            </h2>
            <p className="wk-hood-sub">
              Every state transition, vector brief render, and safety check runs inside your local
              workspace with zero outreach cloud middlemen.
            </p>
          </div>

          {HOOD_CARDS.map((card, i) => (
            <article
              key={card.num}
              className="wk-hood-card"
              data-hood-card
              style={{ "--i": i } as React.CSSProperties}
            >
              <div className="wk-hood-card-top">
                <span className="wk-hood-num">{card.num}</span>
                <span className="wk-hood-metric">{card.metric}</span>
              </div>
              <div>
                <div className="wk-hood-tag">{card.tag}</div>
                <h3 className="wk-hood-card-title">{card.title}</h3>
                <p className="wk-hood-card-desc">{card.detail}</p>
              </div>
            </article>
          ))}

          <div className="wk-hood-corner-note">
            <span className="wk-mascot-glow">
              <picture>
                <source srcSet="./mascot/mascot-scan.webp" type="image/webp" />
                <img
                  src="./mascot/mascot-scan.png"
                  alt="Ember inspecting local SQLite store"
                  width={38}
                  height={38}
                  loading="lazy"
                  decoding="async"
                />
              </picture>
            </span>
            <div>
              <div className="wk-hood-corner-title">SQLite WAL · Bundled SIL OFL Fonts</div>
              <div className="wk-hood-corner-sub">
                Resume facts and OAuth tokens stay on your machine (0o600 file permissions).
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
