import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

type Draft = "cold" | "proof";
type Tone = "bad" | "good" | "check";
type Pose = "scan" | "stamp" | "deliver";

interface Beat {
  chapter: 0 | 1 | 2;
  draft: Draft;
  check?: boolean;
  /** Phrases to highlight. The first one is where the arrow points. */
  anchors: string[];
  tone: Tone;
  pose: Pose;
  kicker: string;
  title: string;
  body: string;
}

const CHAPTERS = ["The usual email", "The rewrite", "The send check"] as const;

const BEATS: Beat[] = [
  {
    chapter: 0,
    draft: "cold",
    anchors: ["cold-to"],
    tone: "bad",
    pose: "scan",
    kicker: "✕ Gets archived",
    title: "Sent to a shared inbox.",
    body: "founders@ gets hundreds of these a week. Nobody in particular owns the reply.",
  },
  {
    chapter: 0,
    draft: "cold",
    anchors: ["cold-subject", "cold-hi"],
    tone: "bad",
    pose: "scan",
    kicker: "✕ Gets archived",
    title: "Could go to any startup.",
    body: "No product, no person, no problem. It reads like a template because it is one.",
  },
  {
    chapter: 0,
    draft: "cold",
    anchors: ["cold-resume", "cold-roadmap"],
    tone: "bad",
    pose: "scan",
    kicker: "✕ Gets archived",
    title: "Hands the founder homework.",
    body: "Read my résumé, then explain your own roadmap. Two chores before any reason to care.",
  },
  {
    chapter: 1,
    draft: "proof",
    anchors: ["proof-subject", "proof-to"],
    tone: "good",
    pose: "stamp",
    kicker: "✓ Gets read",
    title: "Same founder, rewritten.",
    body: "Addressed to the person who owns the code, with the actual bottleneck in the subject line.",
  },
  {
    chapter: 1,
    draft: "proof",
    anchors: ["proof-issue"],
    tone: "good",
    pose: "stamp",
    kicker: "✓ Gets read",
    title: "Names a real issue in their repo.",
    body: "Issue 819, measured from Bengaluru. It shows you ran their code, not just read their homepage.",
  },
  {
    chapter: 1,
    draft: "proof",
    anchors: ["proof-build"],
    tone: "good",
    pose: "stamp",
    kicker: "✓ Gets read",
    title: "Shows work you already did.",
    body: "A Rust prototype that cuts cold sync from 1.9s to 610ms. A number they can check in five minutes.",
  },
  {
    chapter: 1,
    draft: "proof",
    anchors: ["proof-note", "proof-call"],
    tone: "good",
    pose: "stamp",
    kicker: "✓ Gets read",
    title: "One small ask.",
    body: "A one-page note and a 15-minute call. Easy to say yes to, and still under 90 words.",
  },
  {
    chapter: 2,
    draft: "proof",
    check: true,
    anchors: ["check-head"],
    tone: "check",
    pose: "deliver",
    kicker: "✓ Before it sends",
    title: "Checked before it leaves.",
    body: "Every draft is scanned for template phrases, word count, and proof. This one passes in 0.2ms.",
  },
];

const BEAT_SECONDS = 6.2;
/** Choreography of one tip (seconds from the beat change). */
const LAUNCH_AT = 0.16; // after the anticipation crouch
const TRAVEL_SECONDS = 0.62;
const LAND_AT = LAUNCH_AT + TRAVEL_SECONDS;
const ARROW_DELAY = 0.8;
const REACT_AT = 1.3;

const POSE_SRC: Record<Pose, string> = {
  scan: "./mascot/mascot-scan",
  stamp: "./mascot/mascot-stamp",
  deliver: "./mascot/mascot-deliver",
};

interface ArrowGeometry {
  key: number;
  tone: Tone;
  d: string;
  head: string;
  width: number;
  height: number;
  /** Raw points, kept so the line can "boil" without moving its tip. */
  pts: { bx: number; by: number; c1x: number; c1y: number; c2x: number; c2y: number; ex: number; ey: number };
}

/** Deterministic pseudo-random in [-1, 1] for a frame and point index. */
function jitter(frame: number, i: number): number {
  const v = Math.sin(frame * 12.9898 + i * 78.233) * 43758.5453;
  return (v - Math.floor(v)) * 2 - 1;
}

/** Ember's reaction once the arrow lands: a "nope" shake or a happy hop. */
function addReaction(tl: gsap.core.Timeline, ember: HTMLElement, tone: Tone, at: number) {
  if (tone === "bad") {
    tl.to(
      ember,
      { keyframes: { rotation: [0, -8, 7, -5, 3, 0], ease: "sine.inOut" }, duration: 0.6 },
      at
    );
  } else {
    tl.to(ember, { y: -12, scaleX: 0.95, scaleY: 1.06, duration: 0.18, ease: "power2.out" }, at)
      .to(ember, { y: 0, scaleX: 1, scaleY: 1, duration: 0.45, ease: "bounce.out" }, at + 0.18);
  }
}

function readInitialBeat(): number | null {
  if (typeof window === "undefined") return null;
  const raw = new URLSearchParams(window.location.search).get("beat");
  if (raw === null) return null;
  const n = Number(raw);
  return Number.isInteger(n) && n >= 0 && n < BEATS.length ? n : null;
}

/** Highlighted phrase inside the draft. State drives the marker sweep. */
const Mark: React.FC<{
  id: string;
  tone: "bad" | "good";
  on: string[];
  seen: string[];
  children: React.ReactNode;
}> = ({ id, tone, on, seen, children }) => {
  const state = on.includes(id) ? " is-on" : seen.includes(id) ? " is-seen" : "";
  return (
    <span data-anchor={id} className={`wk-lesson-mark is-${tone}${state}`}>
      {children}
    </span>
  );
};

export const DraftAnatomyReel: React.FC<{ onOpenDraftCheck?: () => void }> = ({
  onOpenDraftCheck,
}) => {
  const sectionRef = useRef<HTMLElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const cardRef = useRef<HTMLDivElement | null>(null);
  const bandRef = useRef<HTMLDivElement | null>(null);
  const gutterRef = useRef<HTMLDivElement | null>(null);
  const guideRef = useRef<HTMLDivElement | null>(null);
  const bubbleRef = useRef<HTMLDivElement | null>(null);
  const emberRef = useRef<HTMLDivElement | null>(null);
  const progressRef = useRef<HTMLSpanElement | null>(null);
  const arrowPathRef = useRef<SVGPathElement | null>(null);
  const arrowHeadRef = useRef<SVGPathElement | null>(null);
  const burstRef = useRef<SVGGElement | null>(null);
  const countRef = useRef<HTMLSpanElement | null>(null);
  const travelTl = useRef<gsap.core.Timeline | null>(null);
  const prevDraft = useRef<Draft | null>(null);
  const firstLayout = useRef(true);
  const introPlayed = useRef(false);

  const { reducedMotion, freezeSeconds } = useMotion();
  const [initialBeat] = useState(readInitialBeat);

  const [beat, setBeat] = useState(initialBeat ?? 0);
  const [paused, setPaused] = useState(initialBeat !== null);
  const [hoverPaused, setHoverPaused] = useState(false);
  const [inView, setInView] = useState(false);
  const [narrow, setNarrow] = useState(false);
  const [arrow, setArrow] = useState<ArrowGeometry | null>(null);

  const current = BEATS[beat];
  const markTone: "bad" | "good" = current.draft === "cold" ? "bad" : "good";
  const seen = BEATS.slice(0, beat)
    .filter((b) => b.draft === current.draft)
    .flatMap((b) => b.anchors);
  const autoplay = !reducedMotion && freezeSeconds === null;
  const running = autoplay && !paused && !hoverPaused && inView;

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setInView(true);
      return;
    }
    const io = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), {
      threshold: 0.25,
    });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 980px)");
    const sync = () => setNarrow(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  // Gentle rise of the whole lesson as it scrolls in (translate only, so
  // stage-relative measurements stay exact).
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || reducedMotion || freezeSeconds !== null) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        stage,
        { y: 48 },
        {
          y: 0,
          ease: "none",
          scrollTrigger: {
            trigger: stage,
            start: "top 95%",
            end: "top 50%",
            scrub: 0.5,
            invalidateOnRefresh: true,
          },
        }
      );
    }, sectionRef);
    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  /**
   * Moves Ember next to the phrase being explained and computes the arrow
   * from the speech bubble to that line. Uses offset* for the guide (it is
   * mid-tween while we measure) and client rects for the text target.
   */
  const layoutGuide = useCallback(
    (animate: boolean) => {
      const stage = stageRef.current;
      const card = cardRef.current;
      const gutter = gutterRef.current;
      const guide = guideRef.current;
      const bubble = bubbleRef.current;
      if (!stage || !card || !gutter || !guide || !bubble) return;

      if (narrow) {
        gsap.killTweensOf(guide);
        gsap.set(guide, { clearProps: "transform" });
        gsap.set(bubble, { clearProps: "transform" });
        if (bandRef.current) gsap.set(bandRef.current, { autoAlpha: 0 });
        setArrow(null);
        return;
      }

      const target = stage.querySelector<HTMLElement>(
        `[data-anchor="${BEATS[beat].anchors[0]}"]`
      );
      if (!target) return;

      const s = stage.getBoundingClientRect();
      const c = card.getBoundingClientRect();
      const g = gutter.getBoundingClientRect();
      const lineRect = target.getClientRects()[0] ?? target.getBoundingClientRect();

      const isCheck = BEATS[beat].check === true;

      // Focus band: a soft full-width strip behind the target line(s), so the
      // arrow always lands on something even when the phrase sits mid-line.
      const band = bandRef.current;
      if (band) {
        const rects = Array.from(target.getClientRects());
        const bandTop = Math.min(...rects.map((r) => r.top)) - c.top - 5;
        const bandBottom = Math.max(...rects.map((r) => r.bottom)) - c.top + 5;
        const props = { y: bandTop, height: bandBottom - bandTop, autoAlpha: isCheck ? 0 : 1 };
        if (animate && !reducedMotion && !firstLayout.current) {
          gsap.to(band, {
            ...props,
            duration: TRAVEL_SECONDS,
            delay: LAUNCH_AT,
            ease: "power2.inOut",
            overwrite: true,
          });
        } else {
          gsap.set(band, props);
        }
      }
      const ex = isCheck ? lineRect.right - s.left + 10 : c.right - s.left - 10;
      const ey = lineRect.top + lineRect.height / 2 - s.top;

      // Bubble sits slightly below its line so the arrow arcs up into it.
      const originOffset = bubble.offsetTop + 34;
      const gutterTop = g.top - s.top;
      const maxTop = Math.max(0, g.height - guide.offsetHeight);
      const top = Math.min(Math.max(ey - gutterTop - originOffset + 30, 0), maxTop);

      const bx = g.left - s.left + bubble.offsetLeft - 6;
      const by = gutterTop + top + originOffset;

      const dx = bx - ex;
      const c1x = bx - dx * 0.45;
      const c1y = by + 12;
      const c2x = ex + dx * 0.35;
      const c2y = ey - 26;
      const d = `M ${bx.toFixed(1)} ${by.toFixed(1)} C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${ex.toFixed(1)} ${ey.toFixed(1)}`;

      const angle = Math.atan2(ey - c2y, ex - c2x);
      const len = 10;
      const spread = 0.5;
      const h1x = ex - len * Math.cos(angle - spread);
      const h1y = ey - len * Math.sin(angle - spread);
      const h2x = ex - len * Math.cos(angle + spread);
      const h2y = ey - len * Math.sin(angle + spread);
      const head = `M ${h1x.toFixed(1)} ${h1y.toFixed(1)} L ${ex.toFixed(1)} ${ey.toFixed(1)} L ${h2x.toFixed(1)} ${h2y.toFixed(1)}`;

      const ember = emberRef.current;
      if (animate && !reducedMotion && !firstLayout.current && ember) {
        // One tip = a tiny performance:
        // crouch (anticipation) -> hop on an arc with stretch -> land squash
        // -> bubble swings and settles (follow-through) -> reaction.
        travelTl.current?.kill();
        const tl = gsap.timeline();
        travelTl.current = tl;
        tl.to(ember, { scaleX: 1.14, scaleY: 0.84, y: 6, rotation: 0, duration: LAUNCH_AT, ease: "power2.in" }, 0)
          .to(guide, { y: top, duration: TRAVEL_SECONDS, ease: "power2.inOut" }, LAUNCH_AT)
          .to(ember, { scaleX: 0.9, scaleY: 1.12, duration: 0.16, ease: "power2.out" }, LAUNCH_AT)
          .to(ember, { y: -26, duration: TRAVEL_SECONDS / 2, ease: "sine.out" }, LAUNCH_AT)
          .to(ember, { y: 0, duration: TRAVEL_SECONDS / 2, ease: "sine.in" }, LAUNCH_AT + TRAVEL_SECONDS / 2)
          .to(ember, { scaleX: 1, scaleY: 1, duration: 0.2, ease: "sine.inOut" }, LAUNCH_AT + 0.16)
          .to(ember, { scaleX: 1.16, scaleY: 0.86, duration: 0.08, ease: "power2.out" }, LAND_AT)
          .to(ember, { scaleX: 1, scaleY: 1, duration: 0.6, ease: "elastic.out(1, 0.4)" }, LAND_AT + 0.08)
          .fromTo(
            bubble,
            { rotation: 2.5 },
            { rotation: -1.2, duration: 1, ease: "elastic.out(1, 0.35)" },
            LAND_AT - 0.04
          );
        addReaction(tl, ember, BEATS[beat].tone, REACT_AT);
      } else if (!animate || reducedMotion || firstLayout.current) {
        if (!travelTl.current?.isActive()) gsap.set(guide, { y: top });
        gsap.set(bubble, { rotation: -1.2 });
      }
      firstLayout.current = false;

      setArrow({
        key: beat,
        tone: BEATS[beat].tone,
        d,
        head,
        width: s.width,
        height: s.height,
        pts: { bx, by, c1x, c1y, c2x, c2y, ex, ey },
      });
    },
    [beat, narrow, reducedMotion]
  );

  useLayoutEffect(() => {
    layoutGuide(true);
  }, [layoutGuide]);

  // Keep the arrow attached on resize and once web fonts settle line breaks.
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    const relayout = () => layoutGuide(false);
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(relayout) : null;
    ro?.observe(stage);
    document.fonts?.ready.then(relayout).catch(() => undefined);
    return () => ro?.disconnect();
  }, [layoutGuide]);

  // Draw the arrow on after Ember arrives; only re-runs when the beat changes.
  useLayoutEffect(() => {
    const path = arrowPathRef.current;
    const headEl = arrowHeadRef.current;
    if (!path || !headEl) return;
    if (reducedMotion || freezeSeconds !== null) {
      gsap.set(path, { strokeDashoffset: 0 });
      gsap.set(headEl, { autoAlpha: 1 });
      return;
    }
    const tl = gsap.timeline({ delay: ARROW_DELAY });
    gsap.set(path, { strokeDashoffset: 1 });
    gsap.set(headEl, { autoAlpha: 0 });
    tl.to(path, { strokeDashoffset: 0, duration: 0.55, ease: "power2.out" }).to(
      headEl,
      { autoAlpha: 1, duration: 0.15, ease: "power1.out" },
      "-=0.12"
    );
    // Burst at the tip when a good point lands.
    const burst = burstRef.current;
    if (burst && arrow && arrow.tone !== "bad") {
      const { ex, ey } = arrow.pts;
      gsap.set(burst, { autoAlpha: 0 });
      tl.fromTo(
        burst,
        { autoAlpha: 1, scale: 0.4, svgOrigin: `${ex} ${ey}` },
        { scale: 1.25, duration: 0.45, ease: "power3.out" },
        "-=0.05"
      ).to(burst, { autoAlpha: 0, duration: 0.25, ease: "power1.in" }, "-=0.2");
    } else if (burst) {
      gsap.set(burst, { autoAlpha: 0 });
    }
    return () => {
      tl.kill();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [arrow?.key, reducedMotion, freezeSeconds]);

  // Line boil: once drawn, the arrow re-draws ~8x a second with 1.5px of
  // jitter on its middle, like a hand-drawn frame. The tip never moves.
  useEffect(() => {
    const path = arrowPathRef.current;
    if (!path || !arrow || !running) return;
    const { bx, by, c1x, c1y, c2x, c2y, ex, ey } = arrow.pts;
    const amp = 1.5;
    let frame = 0;
    const id = window.setInterval(() => {
      frame += 1;
      const j = (i: number) => (jitter(frame, i) * amp).toFixed(1);
      path.setAttribute(
        "d",
        `M ${bx} ${by} C ${c1x + +j(1)} ${c1y + +j(2)}, ${c2x + +j(3)} ${c2y + +j(4)}, ${ex} ${ey}`
      );
    }, 125);
    return () => {
      window.clearInterval(id);
      path.setAttribute("d", arrow.d);
    };
  }, [arrow, running]);

  // Count-up (down, here): the word count runs 118 -> 76 when the rewrite starts.
  useEffect(() => {
    const el = countRef.current;
    const from = prevDraft.current;
    prevDraft.current = current.draft;
    if (!el) return;
    const target = current.draft === "cold" ? 118 : 76;
    if (from !== "cold" || current.draft !== "proof" || reducedMotion || freezeSeconds !== null) {
      el.textContent = `${target} words`;
      return;
    }
    const counter = { v: 118 };
    el.textContent = "118 words";
    const tween = gsap.to(counter, {
      v: target,
      duration: 1.1,
      delay: 0.2,
      ease: "power3.out",
      onUpdate: () => {
        el.textContent = `${Math.round(counter.v)} words`;
      },
    });
    return () => {
      tween.kill();
      el.textContent = `${target} words`;
    };
  }, [current.draft, reducedMotion, freezeSeconds]);

  // Pop-in: the first time the section is seen, Ember drops in and lands.
  useEffect(() => {
    const ember = emberRef.current;
    if (!ember || !inView || introPlayed.current) return;
    introPlayed.current = true;
    if (reducedMotion || freezeSeconds !== null) return;
    gsap
      .timeline()
      .fromTo(
        ember,
        { y: -60, scaleX: 0.88, scaleY: 1.16, autoAlpha: 0 },
        { y: 0, autoAlpha: 1, duration: 0.42, ease: "power2.in" }
      )
      .to(ember, { scaleX: 1.18, scaleY: 0.84, duration: 0.08, ease: "power2.out" })
      .to(ember, { scaleX: 1, scaleY: 1, duration: 0.7, ease: "elastic.out(1, 0.35)" });
  }, [inView, reducedMotion, freezeSeconds]);

  // Autoplay: the progress bar inside the bubble is the playhead.
  useEffect(() => {
    const bar = progressRef.current;
    if (!bar) return;
    gsap.killTweensOf(bar);
    // Paused / hovered / offscreen: freeze the bar where it is. Resuming gives
    // the current tip a fresh full read time.
    if (!running) return;
    const tween = gsap.fromTo(
      bar,
      { scaleX: 0 },
      {
        scaleX: 1,
        duration: BEAT_SECONDS,
        ease: "none",
        onComplete: () => setBeat((prev) => (prev + 1) % BEATS.length),
      }
    );
    return () => {
      tween.kill();
    };
  }, [beat, running, autoplay]);

  const goTo = (next: number) => {
    setPaused(true);
    setBeat(((next % BEATS.length) + BEATS.length) % BEATS.length);
  };

  const chapterStart = (chapter: number) => BEATS.findIndex((b) => b.chapter === chapter);

  return (
    <section
      id="anatomy"
      ref={sectionRef}
      className="wk-anatomy-section"
      aria-label="Ember explains a cold email, line by line"
    >
      <div className="wk-container">
        <div className="wk-lesson-head">
          <div>
            <span
              className="wk-eyebrow"
              style={{
                background: "rgba(217, 130, 43, 0.18)",
                borderColor: "rgba(217, 130, 43, 0.42)",
                color: "#FAD29E",
              }}
            >
              <span className="wk-eyebrow-dot" />
              Draft anatomy
            </span>
            <SplitHeadline
              as="h2"
              refreshPriority={0}
              className="wk-section-title"
              ariaLabel="See spray-and-pray turn into a 76-word note."
            >
              <SplitLine>
                See spray-and-pray turn into a <em>76-word note.</em>
              </SplitLine>
            </SplitHeadline>
            <p className="wk-section-sub">
              Ember reads a typical cold email line by line, points at what gets it archived, then
              walks through the rewrite.
            </p>
          </div>

          <div className="wk-lesson-controls">
            <div className="wk-lesson-chapters" role="tablist" aria-label="Lesson chapters">
              {CHAPTERS.map((label, i) => (
                <button
                  key={label}
                  type="button"
                  role="tab"
                  aria-selected={current.chapter === i}
                  className={`wk-lesson-chapter${current.chapter === i ? " is-active" : ""}`}
                  onClick={() => goTo(chapterStart(i))}
                >
                  <span className="wk-lesson-chapter-num">{i + 1}</span>
                  {label}
                </button>
              ))}
            </div>
            <div className="wk-lesson-nav">
              <button
                type="button"
                className="wk-pause-btn"
                onClick={() => goTo(beat - 1)}
                aria-label="Previous tip"
              >
                ←
              </button>
              <button
                type="button"
                className="wk-pause-btn"
                onClick={() => goTo(beat + 1)}
                aria-label="Next tip"
              >
                →
              </button>
              {autoplay && (
                <button
                  type="button"
                  className="wk-pause-btn"
                  onClick={() => setPaused((p) => !p)}
                  aria-pressed={paused}
                >
                  {paused ? "▶ Play" : "❚❚ Pause"}
                </button>
              )}
              {onOpenDraftCheck && (
                <button
                  type="button"
                  className="wk-test-draft-btn"
                  onClick={onOpenDraftCheck}
                >
                  Test your own draft →
                </button>
              )}
            </div>
          </div>
        </div>

        <div
          ref={stageRef}
          className={`wk-lesson-stage${current.check ? " has-check" : ""}${running ? "" : " is-still"}`}
          onMouseEnter={() => setHoverPaused(true)}
          onMouseLeave={() => setHoverPaused(false)}
        >
          {/* The email being taught */}
          <div className="wk-lesson-cardwrap">
            <span className={`wk-lesson-tag is-${markTone}`}>
              {current.draft === "cold" ? "✕ The usual email" : "✓ Rewritten with WarmKnock"}
            </span>

            <div ref={cardRef} className="wk-lesson-card wk-gmail-body">
              <div ref={bandRef} className={`wk-lesson-band is-${markTone}`} aria-hidden="true" />
              <div className="wk-lesson-card-bar">
                <span>New message</span>
                <span ref={countRef} className={`wk-lesson-count is-${markTone}`} />
              </div>

              {current.draft === "cold" ? (
                <div key="cold" className="wk-lesson-card-body">
                  <div className="wk-lesson-meta">
                    <div>
                      <strong>To</strong>
                      <Mark id="cold-to" tone="bad" on={current.anchors} seen={seen}>
                        founders@turso.tech
                      </Mark>
                    </div>
                    <div>
                      <strong>Subject</strong>
                      <Mark id="cold-subject" tone="bad" on={current.anchors} seen={seen}>
                        Summer 2026 Software Engineering Internship Inquiry
                      </Mark>
                    </div>
                  </div>
                  <p>
                    <Mark id="cold-hi" tone="bad" on={current.anchors} seen={seen}>
                      Hi team,
                    </Mark>
                  </p>
                  <p>
                    Saw your recent announcement and wanted to ask about summer engineering openings
                    on your team. I have built full-stack applications with Python, TypeScript, and
                    SQL across several university courses and{" "}
                    <Mark id="cold-resume" tone="bad" on={current.anchors} seen={seen}>
                      attached my generic two-page resume for any open roles.
                    </Mark>
                  </p>
                  <p>
                    Let me know if you have 20 minutes this week{" "}
                    <Mark id="cold-roadmap" tone="bad" on={current.anchors} seen={seen}>
                      to tell me more about your roadmap.
                    </Mark>
                  </p>
                </div>
              ) : (
                <div key="proof" className="wk-lesson-card-body">
                  <div className="wk-lesson-meta">
                    <div>
                      <strong>To</strong>
                      <Mark id="proof-to" tone="good" on={current.anchors} seen={seen}>
                        glauber@turso.tech
                      </Mark>
                    </div>
                    <div>
                      <strong>Subject</strong>
                      <Mark id="proof-subject" tone="good" on={current.anchors} seen={seen}>
                        Turso WAL frame batching on high-RTT links
                      </Mark>
                    </div>
                  </div>
                  <p>Hi Glauber,</p>
                  <p>
                    Benchmarked{" "}
                    <Mark id="proof-issue" tone="good" on={current.anchors} seen={seen}>
                      libSQL embedded replica sync (issue 819)
                    </Mark>{" "}
                    from Bengaluru to us-east today and noticed frame acknowledgements serialize
                    every 64 pages over 120ms RTT links. Built a{" "}
                    <Mark id="proof-build" tone="good" on={current.anchors} seen={seen}>
                      Rust WAL shipping prototype that pipelines 4 batches and cuts cold sync time
                      from 1.9s to 610ms.
                    </Mark>
                  </p>
                  <p>
                    Put together a{" "}
                    <Mark id="proof-note" tone="good" on={current.anchors} seen={seen}>
                      1-page Typst note with the flamegraph
                    </Mark>{" "}
                    for a systems intern role.{" "}
                    <Mark id="proof-call" tone="good" on={current.anchors} seen={seen}>
                      Open to a 15-min call next week?
                    </Mark>
                  </p>
                  <p>Alex</p>
                </div>
              )}
            </div>

            {current.check && (
              <div className="wk-lesson-check" aria-label="Send check results">
                <div className="wk-lesson-check-head">
                  <span>Send check</span>
                  <span data-anchor="check-head" className="wk-lesson-check-pass">
                    0 warnings
                  </span>
                </div>
                {[
                  ["Words", "76 of 90"],
                  ["Names their code", "issue 819"],
                  ["Proof with numbers", "1.9s → 610ms"],
                  ["Template phrases", "none found"],
                ].map(([label, value], i) => (
                  <div
                    key={label}
                    className="wk-lesson-check-row"
                    style={{ "--i": i } as React.CSSProperties}
                  >
                    <span className="wk-lesson-check-tick" aria-hidden="true">
                      ✓
                    </span>
                    <span>{label}</span>
                    <strong>{value}</strong>
                  </div>
                ))}
                <div className="wk-lesson-check-foot">Linear-time scan · 0.2ms</div>
              </div>
            )}
          </div>

          {/* Ember, the guide */}
          <div ref={gutterRef} className="wk-lesson-gutter">
            <div ref={guideRef} className="wk-lesson-guide">
              <div
                ref={bubbleRef}
                className={`wk-lesson-bubble is-${current.tone}`}
                aria-live={paused ? "polite" : "off"}
              >
                <div key={beat} className="wk-lesson-bubble-copy">
                  <span className="wk-lesson-kicker">{current.kicker}</span>
                  <p className="wk-lesson-title" aria-label={current.title}>
                    {current.title.split(" ").map((word, i) => (
                      <span
                        key={i}
                        className="wk-lesson-word"
                        aria-hidden="true"
                        style={{ "--w": i } as React.CSSProperties}
                      >
                        {word}{" "}
                      </span>
                    ))}
                  </p>
                  <p className="wk-lesson-body">{current.body}</p>
                </div>
                <div className="wk-lesson-bubble-foot">
                  <span>
                    Tip {beat + 1} of {BEATS.length}
                  </span>
                  <span
                    className="wk-lesson-progress"
                    aria-hidden="true"
                    style={autoplay ? undefined : { visibility: "hidden" }}
                  >
                    <span ref={progressRef} />
                  </span>
                </div>
              </div>

              <div className="wk-lesson-ember-float">
                <div ref={emberRef} className="wk-lesson-ember">
                  <div className="wk-lesson-breathe">
                  <picture key={current.pose} className="wk-lesson-pose">
                    <source srcSet={`${POSE_SRC[current.pose]}.webp`} type="image/webp" />
                    <img
                      src={`${POSE_SRC[current.pose]}.png`}
                      alt="Ember, the WarmKnock mascot"
                      width={512}
                      height={512}
                      loading="lazy"
                      decoding="async"
                    />
                  </picture>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {arrow && (
            <svg
              className="wk-lesson-arrows"
              width={arrow.width}
              height={arrow.height}
              viewBox={`0 0 ${arrow.width} ${arrow.height}`}
              aria-hidden="true"
            >
              <path
                ref={arrowPathRef}
                className={`wk-lesson-arrow is-${arrow.tone}`}
                d={arrow.d}
                pathLength={1}
              />
              <path
                ref={arrowHeadRef}
                className={`wk-lesson-arrow is-${arrow.tone}`}
                d={arrow.head}
              />
              <g ref={burstRef} className={`wk-lesson-burst is-${arrow.tone}`} style={{ opacity: 0 }}>
                {Array.from({ length: 7 }, (_, i) => {
                  const a = (i / 7) * Math.PI * 2 - Math.PI / 2;
                  const { ex, ey } = arrow.pts;
                  return (
                    <line
                      key={i}
                      x1={ex + Math.cos(a) * 11}
                      y1={ey + Math.sin(a) * 11}
                      x2={ex + Math.cos(a) * 19}
                      y2={ey + Math.sin(a) * 19}
                    />
                  );
                })}
              </g>
            </svg>
          )}
        </div>
      </div>
    </section>
  );
};
