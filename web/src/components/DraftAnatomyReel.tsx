import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

type ReelStep = 0 | 1 | 2;

const REEL_STEPS: { id: ReelStep; label: string; badge: string }[] = [
  { id: 0, label: "01 · Generic Cold Blast", badge: "118 words · 0 signals" },
  { id: 1, label: "02 · Critique & Strip", badge: "3 weak patterns flagged" },
  { id: 2, label: "03 · WarmKnock Proof Note", badge: "76 words · 0 warnings" },
];

export const DraftAnatomyReel: React.FC = () => {
  const sectionRef = useRef<HTMLElement | null>(null);
  const shellRef = useRef<HTMLDivElement | null>(null);
  const sweepRef = useRef<HTMLDivElement | null>(null);
  const progressRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [step, setStep] = useState<ReelStep>(2);
  const [paused, setPaused] = useState(false);
  const [hoverPaused, setHoverPaused] = useState(false);
  const [inView, setInView] = useState(true);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), {
      threshold: 0.2,
    });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  // Scrubbed stage entrance into the dark roasted-espresso section
  useEffect(() => {
    const section = sectionRef.current;
    const shell = shellRef.current;
    if (!section || !shell || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        shell,
        { y: 42, scale: 0.97 },
        {
          y: 0,
          scale: 1,
          ease: "none",
          scrollTrigger: {
            trigger: shell,
            start: "top 92%",
            end: "top 44%",
            scrub: 0.4,
            refreshPriority: 0,
            invalidateOnRefresh: true,
          },
        }
      );
    }, sectionRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  // Compositor-only xPercent light sweep on Step 3
  useEffect(() => {
    if (step === 2 && sweepRef.current && !reducedMotion && freezeSeconds === null) {
      gsap.fromTo(
        sweepRef.current,
        { xPercent: 0, skewX: -14, autoAlpha: 0.92 },
        { xPercent: 470, skewX: -14, autoAlpha: 0, duration: 0.95, ease: "power2.out" }
      );
    }
  }, [step, reducedMotion, freezeSeconds]);

  useEffect(() => {
    const bar = progressRef.current;
    if (bar) {
      gsap.killTweensOf(bar);
      gsap.set(bar, { scaleX: 0 });
    }

    if (reducedMotion || freezeSeconds !== null || paused || hoverPaused || !inView || !bar) {
      if (bar) gsap.set(bar, { scaleX: 0.72 });
      return;
    }

    const tween = gsap.fromTo(
      bar,
      { scaleX: 0 },
      {
        scaleX: 1,
        duration: 3.9,
        ease: "none",
        onComplete: () => {
          setStep((prev) => ((prev + 1) % 3) as ReelStep);
        },
      }
    );

    return () => {
      tween.kill();
    };
  }, [step, paused, hoverPaused, inView, reducedMotion, freezeSeconds]);

  return (
    <section
      id="anatomy"
      ref={sectionRef}
      className="wk-anatomy-section"
      aria-label="Self-playing outreach draft transformation"
    >
      <div className="wk-container">
        <div
          style={{
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "space-between",
            gap: 20,
            flexWrap: "wrap",
          }}
        >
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
              Self-Playing Draft Anatomy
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
              Every founder draft stays under 90 words, names an exact repository bottleneck, and
              links one concrete benchmark from your own work.
            </p>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            {REEL_STEPS.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setStep(s.id)}
                style={{
                  border: "1px solid",
                  borderColor:
                    step === s.id ? "rgba(246, 168, 104, 0.75)" : "var(--wk-mocha-border)",
                  background:
                    step === s.id ? "rgba(200, 90, 50, 0.28)" : "rgba(255, 248, 238, 0.06)",
                  color: "var(--wk-mocha-ink)",
                  borderRadius: 999,
                  padding: "7px 13px",
                  fontFamily: "var(--font-mono)",
                  fontSize: 11.5,
                  cursor: "pointer",
                }}
              >
                {s.label}
              </button>
            ))}

            <button
              type="button"
              className="wk-pause-btn"
              onClick={() => setPaused((p) => !p)}
              aria-pressed={paused}
            >
              {paused ? "▶ Play" : "❚❚ Pause"}
            </button>
          </div>
        </div>

        <div
          ref={shellRef}
          className="wk-anatomy-shell"
          onMouseEnter={() => setHoverPaused(true)}
          onMouseLeave={() => setHoverPaused(false)}
        >
          {/* Warm Gmail Chrome Bar */}
          <div className="wk-gmail-bar">
            <div style={{ display: "inline-flex", alignItems: "center", gap: 12 }}>
              <div className="wk-gmail-dots" aria-hidden="true">
                <span className="wk-gmail-dot" style={{ background: "#E06D5E" }} />
                <span className="wk-gmail-dot" style={{ background: "#D9822B" }} />
                <span className="wk-gmail-dot" style={{ background: "#8B9DC3" }} />
              </div>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "#FBF5EC" }}>
                Gmail Draft Preview · {REEL_STEPS[step].badge}
              </span>
            </div>

            <div
              style={{
                width: 140,
                height: 5,
                borderRadius: 999,
                background: "rgba(255,244,230,0.14)",
                overflow: "hidden",
              }}
              aria-hidden="true"
            >
              <div
                ref={progressRef}
                style={{
                  width: "100%",
                  height: "100%",
                  background: "linear-gradient(90deg, #C85A32, #D9822B)",
                  transformOrigin: "left center",
                }}
              />
            </div>
          </div>

          <div className="wk-anatomy-grid">
            {/* Compose Body */}
            <div className="wk-compose-pane">
              <div ref={sweepRef} className="wk-light-sweep" aria-hidden="true" />

              {step < 2 ? (
                <>
                  <div className="wk-compose-meta">
                    <div>
                      <strong>To:</strong> founders@turso.tech
                    </div>
                    <div>
                      <strong>Subject:</strong>{" "}
                      <span className={step === 1 ? "wk-strike-phrase" : undefined}>
                        Summer 2026 Software Engineering Internship Inquiry
                      </span>
                    </div>
                  </div>

                  <div style={{ fontSize: 15, lineHeight: 1.7, color: "var(--wk-ink)" }}>
                    <p style={{ margin: "0 0 12px" }}>Hi team,</p>
                    <p style={{ margin: "0 0 12px" }}>
                      <span
                        className={step === 1 ? "wk-strike-phrase" : undefined}
                        style={
                          step === 1
                            ? { textDecoration: "line-through", textDecorationColor: "#C85A32" }
                            : undefined
                        }
                      >
                        Saw your recent announcement and wanted to ask about summer engineering
                        openings on your team.
                      </span>{" "}
                      I have built full-stack applications with Python, TypeScript, and SQL across
                      several university courses and{" "}
                      <span
                        className={step === 1 ? "wk-strike-phrase" : undefined}
                        style={
                          step === 1
                            ? { textDecoration: "line-through", textDecorationColor: "#C85A32" }
                            : undefined
                        }
                      >
                        attached my generic two-page resume for any open roles.
                      </span>
                    </p>
                    <p style={{ margin: 0 }}>
                      Let me know if you have 20 minutes this week to tell me more about your
                      roadmap.
                    </p>
                  </div>
                </>
              ) : (
                <>
                  <div className="wk-compose-meta">
                    <div>
                      <strong>To:</strong> glauber@turso.tech
                    </div>
                    <div>
                      <strong>Subject:</strong>{" "}
                      <span className="wk-proof-amber">
                        Turso WAL frame batching on high-RTT links
                      </span>
                    </div>
                  </div>

                  <div style={{ fontSize: 15, lineHeight: 1.7, color: "var(--wk-ink)" }}>
                    <p style={{ margin: "0 0 12px" }}>Hi Glauber,</p>
                    <p style={{ margin: "0 0 12px" }}>
                      Benchmarked{" "}
                      <span className="wk-proof-amber">
                        libSQL embedded replica sync (issue 819)
                      </span>{" "}
                      from Bengaluru to us-east today and noticed frame acknowledgements serialize
                      every 64 pages over 120ms RTT links. Built a{" "}
                      <span className="wk-proof-slate">
                        Rust WAL shipping prototype that pipelines 4 batches
                      </span>{" "}
                      and cuts cold sync time from 1.9s to 610ms.
                    </p>
                    <p style={{ margin: "0 0 12px" }}>
                      Put together a{" "}
                      <span className="wk-proof-amber">1-page Typst note with the flamegraph</span>{" "}
                      for a systems intern role. Open to a 15-min call next week?
                    </p>
                    <p style={{ margin: 0 }}>Alex</p>
                  </div>
                </>
              )}
            </div>

            {/* Right Annotation Rail */}
            <div className="wk-annotations-pane">
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div
                  style={{
                    fontFamily: "var(--font-mono)",
                    fontSize: 11,
                    letterSpacing: "0.05em",
                    textTransform: "uppercase",
                    color: "#F8CE97",
                  }}
                >
                  {step < 2 ? "Why Founders Archive Cold Blasts" : "Why Founders Reply"}
                </div>

                {step < 2 ? (
                  <>
                    <div className="wk-callout-pill">
                      <strong style={{ color: "#F6A192" }}>× Fits 500 random startups</strong>
                      <div style={{ color: "var(--wk-mocha-muted)", marginTop: 3 }}>
                        Zero mention of libSQL, WAL frames, or any public repository codepath.
                      </div>
                    </div>
                    <div className="wk-callout-pill">
                      <strong style={{ color: "#F6A192" }}>× Asks the founder to do work</strong>
                      <div style={{ color: "var(--wk-mocha-muted)", marginTop: 3 }}>
                        Dumps a generalist resume and asks them to explain their own roadmap.
                      </div>
                    </div>
                  </>
                ) : (
                  <>
                    <div className="wk-callout-pill">
                      <strong style={{ color: "#FAD29E" }}>✓ Honey-Amber: Live Repo Proof</strong>
                      <div style={{ color: "var(--wk-mocha-muted)", marginTop: 3 }}>
                        Names issue 819 and quotes reproducible 1.9s → 610ms latency numbers.
                      </div>
                    </div>
                    <div className="wk-callout-pill">
                      <strong style={{ color: "#C5D4F2" }}>✓ Slate: Relevant Shipped Code</strong>
                      <div style={{ color: "var(--wk-mocha-muted)", marginTop: 3 }}>
                        Connects one directly relevant Rust prototype + 1-page PDF attachment.
                      </div>
                    </div>
                  </>
                )}
              </div>

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  paddingTop: 12,
                  borderTop: "1px solid var(--wk-mocha-border)",
                  fontFamily: "var(--font-mono)",
                  fontSize: 11.5,
                  color: "var(--wk-mocha-muted)",
                }}
              >
                <span>Linear-time prose check</span>
                <span style={{ color: "#FAD29E", fontWeight: 600 }}>0.2ms · O(N)</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
