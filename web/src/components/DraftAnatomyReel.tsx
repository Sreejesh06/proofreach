import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

type Draft = "cold" | "proof";
type Tone = "bad" | "good" | "check";
type Pose = "scan" | "knock" | "deliver" | "stamp";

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

const CHAPTERS = ["The usual email", "The rewrite", "Draft & reply"] as const;

const BEATS: Beat[] = [
  {
    chapter: 0,
    draft: "cold",
    anchors: ["cold-to", "cold-subject"],
    tone: "bad",
    pose: "scan",
    kicker: "✕ Gets archived",
    title: "Generic subject & group inbox",
    body: "founders@turso.tech gets hundreds of vague inquiries a week. Nobody owns the reply, and the subject looks mass-mailed.",
  },
  {
    chapter: 0,
    draft: "cold",
    anchors: ["cold-ask", "cold-flattery"],
    tone: "bad",
    pose: "scan",
    kicker: "✕ Gets archived",
    title: 'Empty flattery & "pick your brain" ask',
    body: 'Opening with "hope this finds you well" and asking for an unscheduled coffee chat puts all the work on the founder.',
  },
  {
    chapter: 1,
    draft: "proof",
    anchors: ["proof-issue", "proof-to", "proof-subject"],
    tone: "good",
    pose: "knock",
    kicker: "✓ Gets read",
    title: "Named founder + open 0-PR issue (#819)",
    body: "Sent directly to glauber@turso.tech and cites libSQL #819, an open replication bottleneck with zero competing pull requests.",
  },
  {
    chapter: 1,
    draft: "proof",
    anchors: ["proof-build", "proof-note", "proof-call"],
    tone: "good",
    pose: "deliver",
    kicker: "✓ Gets read",
    title: "Measured prototype + 1-page PDF brief",
    body: "Brings a concrete Rust WAL benchmark (1.9s to 610ms) alongside an attached 1-page PDF note and an easy 15-minute ask.",
  },
  {
    chapter: 2,
    draft: "proof",
    check: true,
    anchors: ["check-head"],
    tone: "good",
    pose: "stamp",
    kicker: "✓ Staged & replied",
    title: "Saved to Gmail Drafts · Founder replied in 4h",
    body: "0 filler cliches · 76 words · 2 repo citations. Saved to Gmail Drafts for your manual review. Outcome: Glauber replied in 4h.",
  },
];

/** Pinned scroll per tip, as a fraction of the viewport height. */
const SCROLL_PER_TIP = 0.48;
/** First tip of the rewritten draft. */
const PROOF_START = BEATS.findIndex((b) => b.draft === "proof");
/** The rewrite wipes in over the last 45% of the scroll before PROOF_START. */
const WIPE_SPAN = 0.45;
/** Choreography of one tip (seconds from the beat change). */
const LAUNCH_AT = 0.16;
const TRAVEL_SECONDS = 0.62;
const LAND_AT = LAUNCH_AT + TRAVEL_SECONDS;
const ARROW_DELAY = 0.8;
const REACT_AT = 1.3;

const POSE_SRC: Record<Pose, string> = {
  scan: "./mascot/mascot-scan",
  knock: "./mascot/mascot-knock",
  deliver: "./mascot/mascot-deliver",
  stamp: "./mascot/mascot-stamp",
};

interface ArrowGeometry {
  key: number;
  tone: Tone;
  d: string;
  head: string;
  width: number;
  height: number;
  /** Raw points, kept so the line can "boil" without moving its tip. */
  pts: {
    bx: number;
    by: number;
    c1x: number;
    c1y: number;
    c2x: number;
    c2y: number;
    ex: number;
    ey: number;
  };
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
  const coldBodyRef = useRef<HTMLDivElement | null>(null);
  const proofBodyRef = useRef<HTMLDivElement | null>(null);
  const wipeLineRef = useRef<HTMLDivElement | null>(null);
  const numeralRef = useRef<HTMLDivElement | null>(null);
  const numeralWrapRef = useRef<HTMLDivElement | null>(null);
  const leanRef = useRef<HTMLDivElement | null>(null);
  const arrowsWrapRef = useRef<HTMLDivElement | null>(null);
  const travelTl = useRef<gsap.core.Timeline | null>(null);
  const firstLayout = useRef(true);

  const { reducedMotion, freezeSeconds } = useMotion();
  const [initialBeat] = useState(readInitialBeat);

  const [beat, setBeat] = useState(initialBeat ?? 0);
  const [inView, setInView] = useState(false);
  const [narrow, setNarrow] = useState(false);
  const [arrow, setArrow] = useState<ArrowGeometry | null>(null);

  const current = BEATS[beat];
  const markTone: "bad" | "good" = current.draft === "cold" ? "bad" : "good";
  const seenFor = (draft: Draft) =>
    BEATS.slice(0, beat)
      .filter((b) => b.draft === draft)
      .flatMap((b) => b.anchors);
  const seenCold = seenFor("cold");
  const seenProof = seenFor("proof");
  /** Scroll drives the lesson. Off for reduced motion, ?t= freeze and ?beat= pinning. */
  const scrollDriven = !reducedMotion && freezeSeconds === null && initialBeat === null;
  const running = !reducedMotion && freezeSeconds === null && inView;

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

  /**
   * Rewrite wipe, 0 -> 1. The proof draft is revealed from the top while the
   * cold draft is clipped away below the same edge, so the two never overlap.
   * clip-path doesn't change layout or client rects, so arrow maths is safe.
   */
  const applyWipe = useCallback((w: number) => {
    const cold = coldBodyRef.current;
    const proof = proofBodyRef.current;
    if (!cold || !proof) return;
    const pct = w * 100;
    cold.style.clipPath = `inset(${pct.toFixed(2)}% 0 0 0)`;
    proof.style.clipPath = `inset(0 0 ${(100 - pct).toFixed(2)}% 0)`;
    const line = wipeLineRef.current;
    if (line) {
      gsap.set(line, { y: w * proof.offsetHeight, autoAlpha: w > 0.002 && w < 0.998 ? 1 : 0 });
    }
    const count = countRef.current;
    if (count) count.textContent = `${Math.round(118 - 42 * w)} words`;
  }, []);

  // Without scroll driving (reduced motion, ?beat= pins), the wipe follows the tip.
  useEffect(() => {
    if (!scrollDriven) applyWipe(beat >= PROOF_START ? 1 : 0);
  }, [beat, scrollDriven, applyWipe]);

  /**
   * Pinned Before & After scroll story (refreshPriority: 5 between Architecture 10 and Footer 0):
   * 1. Approach (scrub): the email opens from a soft clip, Ember focuses in.
   * 2. Pin (story): scroll position picks one of 5 beats and scrubs the rewrite wipe.
   * 3. Depth (scrub): oversized chapter number drifts slower than the content.
   */
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !scrollDriven) return;
    const n = BEATS.length;
    const pinStart = narrow ? "top 64px" : "center 54%";
    const pinDistance = () => Math.round(window.innerHeight * SCROLL_PER_TIP * n);
    const wipeAt = (raw: number) =>
      gsap.utils.clamp(0, 1, (raw - (PROOF_START - WIPE_SPAN)) / WIPE_SPAN);

    const ctx = gsap.context(() => {
      gsap
        .timeline({
          scrollTrigger: {
            trigger: stage,
            start: "top bottom",
            end: pinStart,
            scrub: 1,
            refreshPriority: 5,
            invalidateOnRefresh: true,
          },
        })
        .fromTo(
          cardRef.current,
          { clipPath: "inset(7% 6% 12% 6% round 30px)" },
          { clipPath: "inset(0% 0% 0% 0% round 20px)", ease: "none" },
          0
        )
        .fromTo(
          gutterRef.current,
          { autoAlpha: 0, filter: "blur(6px)" },
          { autoAlpha: 1, filter: "blur(0px)", ease: "none" },
          0.3
        )
        .fromTo(arrowsWrapRef.current, { autoAlpha: 0 }, { autoAlpha: 1, ease: "none" }, 0.55)
        .fromTo(numeralWrapRef.current, { autoAlpha: 0 }, { autoAlpha: 1, ease: "none" }, 0);

      gsap.fromTo(
        numeralRef.current,
        { yPercent: 28 },
        {
          yPercent: -22,
          ease: "none",
          scrollTrigger: {
            trigger: stage,
            start: "top bottom",
            end: () => `+=${window.innerHeight + pinDistance()}`,
            scrub: 1.2,
            refreshPriority: 5,
            invalidateOnRefresh: true,
          },
        }
      );

      const story = ScrollTrigger.create({
        trigger: stage,
        start: pinStart,
        end: () => `+=${pinDistance()}`,
        pin: true,
        pinSpacing: true,
        anticipatePin: 1,
        refreshPriority: 5,
        invalidateOnRefresh: true,
        onUpdate: (self) => {
          const raw = self.progress * n;
          const next = Math.min(n - 1, Math.floor(raw));
          setBeat((prev) => (prev === next ? prev : next));
          const bar = progressRef.current;
          if (bar) gsap.set(bar, { scaleX: Math.min(1, raw - next) });
          applyWipe(wipeAt(raw));
        },
      });
      applyWipe(wipeAt(story.progress * n));
    }, sectionRef);
    return () => ctx.revert();
  }, [scrollDriven, narrow, applyWipe]);

  // Pointer depth: Ember drifts subtly with the cursor, the numeral against it.
  useEffect(() => {
    const section = sectionRef.current;
    const lean = leanRef.current;
    const numeral = numeralWrapRef.current;
    if (!section || !lean || !numeral || reducedMotion || freezeSeconds !== null) return;
    if (!window.matchMedia("(pointer: fine)").matches) return;
    const opts = { duration: 0.8, ease: "power3.out" };
    const leanX = gsap.quickTo(lean, "x", opts);
    const leanY = gsap.quickTo(lean, "y", opts);
    const numX = gsap.quickTo(numeral, "x", opts);
    const numY = gsap.quickTo(numeral, "y", opts);
    const onMove = (e: PointerEvent) => {
      const r = section.getBoundingClientRect();
      const x = e.clientX - (r.left + r.width / 2);
      const y = e.clientY - window.innerHeight / 2;
      leanX(x * 0.012);
      leanY(y * 0.012);
      numX(x * -0.03);
      numY(y * -0.03);
    };
    const onLeave = () => {
      leanX(0);
      leanY(0);
      numX(0);
      numY(0);
    };
    section.addEventListener("pointermove", onMove);
    section.addEventListener("pointerleave", onLeave);
    return () => {
      section.removeEventListener("pointermove", onMove);
      section.removeEventListener("pointerleave", onLeave);
    };
  }, [reducedMotion, freezeSeconds]);

  /**
   * Moves Ember next to the phrase being explained and computes the arrow
   * from the speech bubble to that line.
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
        travelTl.current?.kill();
        const tl = gsap.timeline();
        travelTl.current = tl;
        tl.to(
          ember,
          { scaleX: 1.14, scaleY: 0.84, y: 6, rotation: 0, duration: LAUNCH_AT, ease: "power2.in" },
          0
        )
          .to(guide, { y: top, duration: TRAVEL_SECONDS, ease: "power2.inOut" }, LAUNCH_AT)
          .to(ember, { scaleX: 0.9, scaleY: 1.12, duration: 0.16, ease: "power2.out" }, LAUNCH_AT)
          .to(ember, { y: -26, duration: TRAVEL_SECONDS / 2, ease: "sine.out" }, LAUNCH_AT)
          .to(
            ember,
            { y: 0, duration: TRAVEL_SECONDS / 2, ease: "sine.in" },
            LAUNCH_AT + TRAVEL_SECONDS / 2
          )
          .to(ember, { scaleX: 1, scaleY: 1, duration: 0.2, ease: "sine.inOut" }, LAUNCH_AT + 0.16)
          .to(ember, { scaleX: 1.16, scaleY: 0.86, duration: 0.08, ease: "power2.out" }, LAND_AT)
          .to(ember, { scaleX: 1, scaleY: 1, duration: 0.7, ease: "elastic.out(1, 0.6)" }, LAND_AT + 0.08)
          .fromTo(
            bubble,
            { rotation: 2.2 },
            { rotation: -1.2, duration: 1.1, ease: "power4.out" },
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
      gsap.set(path, { strokeDashoffset: 0, autoAlpha: 1 });
      gsap.set(headEl, { autoAlpha: 1 });
      return;
    }
    const tl = gsap.timeline({ delay: ARROW_DELAY });
    gsap.set(path, { strokeDashoffset: 1, autoAlpha: 0 });
    gsap.set(headEl, { autoAlpha: 0 });
    tl.set(path, { autoAlpha: 1 })
      .to(path, { strokeDashoffset: 0, duration: 0.7, ease: "expo.out" })
      .to(headEl, { autoAlpha: 1, duration: 0.15, ease: "power1.out" }, "-=0.12");

    const burst = burstRef.current;
    if (burst && arrow && arrow.tone !== "bad") {
      const { ex, ey } = arrow.pts;
      gsap.set(burst, { autoAlpha: 0 });
      tl.fromTo(
        burst,
        { autoAlpha: 1, scale: 0.4, svgOrigin: `${ex} ${ey}` },
        { scale: 1.25, duration: 0.45, ease: "power3.out", immediateRender: false },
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

  // Line boil: subtle hand-drawn frame jitter while keeping the tip locked.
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

  // Used when scroll does not drive the lesson (reduced motion, QA pins).
  const goTo = (next: number) => {
    setBeat(((next % BEATS.length) + BEATS.length) % BEATS.length);
  };

  return (
    <section
      id="anatomy"
      ref={sectionRef}
      className="wk-anatomy-section"
      aria-label="Before and after cold email comparison"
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
              Before &amp; After
            </span>
            <SplitHeadline
              as="h2"
              refreshPriority={5}
              className="wk-section-title"
              ariaLabel="Turn a generic cold email into a 76-word note."
            >
              <SplitLine>
                Turn a generic cold email into a <em>76-word note.</em>
              </SplitLine>
            </SplitHeadline>
            <p className="wk-section-sub">
              Keep scrolling. See why a typical internship email gets archived, and how citing one
              open GitHub issue earns a founder reply.
            </p>
          </div>

          <div className="wk-lesson-controls">
            <div className="wk-lesson-nav">
              {!scrollDriven && (
                <>
                  <button
                    type="button"
                    className="wk-pause-btn"
                    onClick={() => goTo(beat - 1)}
                    aria-label="Previous step"
                  >
                    ←
                  </button>
                  <button
                    type="button"
                    className="wk-pause-btn"
                    onClick={() => goTo(beat + 1)}
                    aria-label="Next step"
                  >
                    →
                  </button>
                </>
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
        >
          {/* Depth layer: oversized chapter number, slower than the content */}
          <div ref={numeralWrapRef} className="wk-lesson-numeral" aria-hidden="true">
            <div ref={numeralRef} className="wk-lesson-numeral-drift">
              <span key={current.chapter} className="wk-lesson-numeral-digit">
                0{current.chapter + 1}
              </span>
            </div>
          </div>

          {/* The email being taught */}
          <div className="wk-lesson-cardwrap">
            <span className={`wk-lesson-tag is-${markTone}`}>
              {current.draft === "cold"
                ? "✕ Spray-and-pray email"
                : "✓ WarmKnock draft · Turso #819"}
            </span>

            <div ref={cardRef} className="wk-lesson-card">
              <div ref={bandRef} className={`wk-lesson-band is-${markTone}`} aria-hidden="true" />

              <div className="wk-lesson-card-bar">
                <span>New Message</span>
                <span ref={countRef} className={`wk-lesson-count is-${markTone}`} />
              </div>

              <div className="wk-lesson-bodies">
                <div ref={coldBodyRef} className="wk-lesson-card-body is-cold">
                  <div className="wk-lesson-meta">
                    <div>
                      <strong>To</strong>
                      <Mark id="cold-to" tone="bad" on={current.anchors} seen={seenCold}>
                        founders@turso.tech
                      </Mark>
                    </div>
                    <div>
                      <strong>Subject</strong>
                      <Mark id="cold-subject" tone="bad" on={current.anchors} seen={seenCold}>
                        Summer 2026 Software Engineering Internship Inquiry
                      </Mark>
                    </div>
                  </div>
                  <p>
                    Hi team,{" "}
                    <Mark id="cold-flattery" tone="bad" on={current.anchors} seen={seenCold}>
                      I hope this email finds you well!
                    </Mark>
                  </p>
                  <p>
                    Saw your recent announcement and wanted to ask about summer engineering openings
                    on your team. I have built full-stack applications with Python, TypeScript, and
                    SQL across several university courses and attached my generic two-page resume
                    for any open roles.
                  </p>
                  <p>
                    Would love to grab an unscheduled coffee chat this week to{" "}
                    <Mark id="cold-ask" tone="bad" on={current.anchors} seen={seenCold}>
                      pick your brain about your roadmap.
                    </Mark>
                  </p>
                </div>

                <div ref={proofBodyRef} className="wk-lesson-card-body is-proof">
                  <div className="wk-lesson-meta">
                    <div>
                      <strong>To</strong>
                      <Mark id="proof-to" tone="good" on={current.anchors} seen={seenProof}>
                        glauber@turso.tech
                      </Mark>
                    </div>
                    <div>
                      <strong>Subject</strong>
                      <Mark id="proof-subject" tone="good" on={current.anchors} seen={seenProof}>
                        Turso WAL frame batching on high-RTT links
                      </Mark>
                    </div>
                  </div>
                  <p>Hi Glauber,</p>
                  <p>
                    Benchmarked{" "}
                    <Mark id="proof-issue" tone="good" on={current.anchors} seen={seenProof}>
                      libSQL embedded replica sync (issue #819)
                    </Mark>{" "}
                    from Bengaluru to us-east today and noticed frame acknowledgements serialize
                    every 64 pages over 120ms RTT links. Built a{" "}
                    <Mark id="proof-build" tone="good" on={current.anchors} seen={seenProof}>
                      Rust WAL shipping prototype that pipelines 4 batches and cuts cold sync time
                      from 1.9s to 610ms.
                    </Mark>
                  </p>
                  <p>
                    Put together a{" "}
                    <Mark id="proof-note" tone="good" on={current.anchors} seen={seenProof}>
                      1-page PDF brief with the flamegraph
                    </Mark>{" "}
                    for a systems intern role.{" "}
                    <Mark id="proof-call" tone="good" on={current.anchors} seen={seenProof}>
                      Open to a 15-min call next week?
                    </Mark>
                  </p>
                  <p>Alex</p>
                </div>

                <div className="wk-lesson-wipe-track" aria-hidden="true">
                  <div ref={wipeLineRef} className="wk-lesson-wipe-line" />
                </div>
              </div>
            </div>

            {current.check && (
              <div className="wk-lesson-check" aria-label="Local draft verification and outcome">
                <div className="wk-lesson-check-head">
                  <span>Draft check</span>
                  <span data-anchor="check-head" className="wk-lesson-check-pass">
                    Gmail Draft
                  </span>
                </div>
                {[
                  ["Style", "0 filler cliches"],
                  ["Length", "76 words"],
                  ["Proof", "2 repo citations"],
                  ["Outcome", "Glauber replied in 4h"],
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
                <div className="wk-lesson-check-foot">Checked locally before drafting</div>
              </div>
            )}
          </div>

          {/* Ember's column */}
          <div ref={gutterRef} className="wk-lesson-gutter">
            <div ref={guideRef} className="wk-lesson-guide">
              <div
                ref={bubbleRef}
                className={`wk-lesson-bubble is-${current.tone}`}
                aria-live="polite"
              >
                <div key={beat} className="wk-lesson-bubble-copy">
                  <span className="wk-lesson-kicker">{current.kicker}</span>
                  <p className="wk-lesson-title" aria-label={current.title}>
                    {current.title.split(" ").map((word, i) => (
                      <React.Fragment key={i}>
                        <span className="wk-lesson-word-mask" aria-hidden="true">
                          <span
                            className="wk-lesson-word"
                            style={{ "--w": i } as React.CSSProperties}
                          >
                            {word}
                          </span>
                        </span>{" "}
                      </React.Fragment>
                    ))}
                  </p>
                  <p className="wk-lesson-body">{current.body}</p>
                </div>
                <div className="wk-lesson-bubble-foot">
                  <span>
                    {beat + 1}/{BEATS.length} · {CHAPTERS[current.chapter]}
                  </span>
                  <span
                    className="wk-lesson-progress"
                    aria-hidden="true"
                    style={scrollDriven ? undefined : { visibility: "hidden" }}
                  >
                    <span ref={progressRef} />
                  </span>
                </div>
              </div>

              <div className="wk-lesson-ember-float">
                <div ref={leanRef} className="wk-lesson-lean" data-velocity-item="2.4">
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
          </div>

          <div ref={arrowsWrapRef} className="wk-lesson-arrows-wrap">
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
                <g
                  ref={burstRef}
                  className={`wk-lesson-burst is-${arrow.tone}`}
                  style={{ opacity: 0 }}
                >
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
      </div>
    </section>
  );
};
