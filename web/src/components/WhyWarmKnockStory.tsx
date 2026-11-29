import React, { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

const MATRIX_ROWS = [
  {
    dimension: "Primary artifact",
    boards: { ok: false, text: "Generic 2-page resume in a 1,200-applicant ATS pile" },
    llmCold: { ok: false, text: "Flattery paragraph generated from homepage tagline" },
    warmKnock: { ok: true, text: "1-page Typst engineering note tied to a real open repo issue" },
  },
  {
    dimension: "Technical specificity",
    boards: { ok: false, text: "Zero startup-specific benchmarks or code paths" },
    llmCold: { ok: false, text: "Hallucinates stack details or repeats press releases" },
    warmKnock: { ok: true, text: "Verifies public issues with 0 open PRs + matches your CV work" },
  },
  {
    dimension: "Sending safety",
    boards: { ok: false, text: "Opaque portal black hole with automated rejection" },
    llmCold: { ok: false, text: "Bulk sequences risk burning domain reputation" },
    warmKnock: { ok: true, text: "Strict draft-only Gmail guardrail; you review and click Send" },
  },
  {
    dimension: "Marginal API cost",
    boards: { ok: true, text: "Free to submit, low founder visibility" },
    llmCold: { ok: false, text: "$49 to $149/mo enrichment and sequencing subscriptions" },
    warmKnock: { ok: true, text: "$0 extra API keys inside Claude Code, Cursor, or local CLI" },
  },
];

export const WhyWarmKnockStory: React.FC = () => {
  const sectionRef = useRef<HTMLElement | null>(null);
  const replyCardRef = useRef<HTMLDivElement | null>(null);
  const arrowPathRef = useRef<SVGPathElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const section = sectionRef.current;
    const replyCard = replyCardRef.current;
    if (!section || !replyCard || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        replyCard,
        { y: 34 },
        {
          y: -14,
          ease: "none",
          scrollTrigger: {
            trigger: section,
            start: "top bottom",
            end: "bottom top",
            scrub: 1.0,
          },
        }
      );

      if (arrowPathRef.current) {
        gsap.fromTo(
          arrowPathRef.current,
          { strokeDashoffset: 1 },
          {
            strokeDashoffset: 0,
            duration: 1.1,
            ease: "power3.out",
            scrollTrigger: {
              trigger: replyCard,
              start: "top 82%",
              once: true,
            },
          }
        );
      }
    }, sectionRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  return (
    <section id="story" ref={sectionRef} className="wk-story-section">
      <div className="wk-container">
        <span className="wk-eyebrow">
          <span className="wk-eyebrow-dot" />
          Why WarmKnock Exists
        </span>
        <SplitHeadline
          as="h2"
          className="wk-section-title"
          ariaLabel="Founders ignore volume. They reply to working proof."
        >
          <SplitLine>
            Founders ignore volume. They reply to <em>working proof.</em>
          </SplitLine>
        </SplitHeadline>
        <p className="wk-section-sub">
          Seed and Series A engineering teams rarely have time to screen 1,200 portal resumes,
          yet they read concise notes that reproduce an open bug or benchmark a real bottleneck.
        </p>

        <div className="wk-contrast-cards">
          {/* Left: 1,284-row Applicant Portal Pile */}
          <div className="wk-portal-pile" aria-label="Standard applicant tracking queue">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: 14,
              }}
            >
              <span
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 11.5,
                  color: "var(--wk-ink-muted)",
                  textTransform: "uppercase",
                  letterSpacing: "0.04em",
                }}
              >
                Inbound ATS Queue · 1,284 Applicants
              </span>
              <span
                style={{
                  padding: "3px 9px",
                  borderRadius: 999,
                  background: "var(--wk-coral-bg)",
                  border: "1px solid var(--wk-coral-rim)",
                  color: "#993B2E",
                  fontFamily: "var(--font-mono)",
                  fontSize: 11,
                  fontWeight: 600,
                }}
              >
                Avg review: 6 sec
              </span>
            </div>

            <div className="wk-portal-row">
              <span>#845 · resume_final_v4.pdf</span>
              <span>Queued 18d ago</span>
            </div>
            <div className="wk-portal-row">
              <span>#846 · swe_generalist_cv.pdf</span>
              <span>Queued 19d ago</span>
            </div>
            <div className="wk-portal-row is-you">
              <span>#847 · You · strong_systems_projects.pdf</span>
              <span>Unread · Buried</span>
            </div>
            <div className="wk-portal-row">
              <span>#848 · fullstack_applicant_2026.pdf</span>
              <span>Queued 19d ago</span>
            </div>
            <div className="wk-portal-row" style={{ marginBottom: 0, opacity: 0.68 }}>
              <span>#849 · +435 unreviewed rows below</span>
              <span>Auto-archived</span>
            </div>
          </div>

          {/* Right: Scrubbed Foreground Founder Gmail Reply Card */}
          <div ref={replyCardRef} className="wk-founder-reply-card">
            <div className="wk-reply-header">
              <div className="wk-reply-sender">
                <div className="wk-reply-avatar">
                  <img
                    src="./logos/turso.svg"
                    alt="Turso"
                    width={24}
                    height={24}
                    loading="lazy"
                    decoding="async"
                  />
                </div>
                <div>
                  <div style={{ fontWeight: 700, fontSize: 14.5, color: "var(--wk-ink)" }}>
                    Glauber Costa · Founder
                  </div>
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontSize: 11.5,
                      color: "var(--wk-ink-muted)",
                    }}
                  >
                    Re: Turso WAL frame batching on high-RTT links
                  </div>
                </div>
              </div>

              <span className="wk-guardrail-pill">Replied in 4h</span>
            </div>

            <p style={{ margin: "0 0 16px", fontSize: 15, lineHeight: 1.62, color: "var(--wk-ink)" }}>
              &ldquo;Read your 1-page note and checked the 4-batch WAL flamegraph against issue
              819. Super clean repro. Are you free Thursday at 11am EST to walk our storage team
              through your Rust benchmark script?&rdquo;
            </p>

            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
                flexWrap: "wrap",
                padding: "10px 14px",
                borderRadius: 14,
                background: "var(--wk-almond)",
                border: "1px solid var(--wk-border)",
              }}
            >
              <div style={{ display: "inline-flex", alignItems: "center", gap: 9 }}>
                <span
                  style={{
                    width: 24,
                    height: 24,
                    borderRadius: 999,
                    background: "var(--wk-terracotta)",
                    color: "var(--wk-cream)",
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: 11,
                    fontWeight: 700,
                  }}
                >
                  ✦
                </span>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 12 }}>
                  turso-linear_minimal.pdf · 46 KB
                </span>
              </div>

              <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <svg width="56" height="20" viewBox="0 0 56 20" fill="none" aria-hidden="true">
                  <path
                    ref={arrowPathRef}
                    d="M2 14 C18 4, 36 4, 52 11"
                    stroke="#D9822B"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    pathLength={1}
                    strokeDasharray={1}
                    strokeDashoffset={0}
                  />
                </svg>
                <span className="wk-mascot-glow">
                  <picture>
                    <source srcSet="./mascot/mascot-deliver.webp" type="image/webp" />
                    <img
                      src="./mascot/mascot-deliver.png"
                      alt="Ember WarmKnock mascot"
                      width={34}
                      height={34}
                      loading="lazy"
                      decoding="async"
                      style={{ position: "relative", zIndex: 1 }}
                    />
                  </picture>
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* 3-Column Hairline Comparison Matrix */}
        <div className="wk-matrix-wrap">
          <table className="wk-matrix-table">
            <thead>
              <tr>
                <th style={{ width: "18%" }}>Dimension</th>
                <th style={{ width: "26%" }}>Job Boards &amp; Auto-Apply</th>
                <th style={{ width: "26%" }}>Generic LLM Cold Emails</th>
                <th className="is-wk" style={{ width: "30%", color: "var(--wk-terracotta-deep)" }}>
                  WarmKnock (Local Proof)
                </th>
              </tr>
            </thead>
            <tbody>
              {MATRIX_ROWS.map((row) => (
                <tr key={row.dimension}>
                  <td style={{ fontWeight: 600, color: "var(--wk-ink)" }}>{row.dimension}</td>
                  <td style={{ color: "var(--wk-ink-soft)" }}>
                    <span className={row.boards.ok ? "wk-mark-yes" : "wk-mark-no"}>
                      {row.boards.ok ? "✓" : "×"}
                    </span>
                    {row.boards.text}
                  </td>
                  <td style={{ color: "var(--wk-ink-soft)" }}>
                    <span className={row.llmCold.ok ? "wk-mark-yes" : "wk-mark-no"}>
                      {row.llmCold.ok ? "✓" : "×"}
                    </span>
                    {row.llmCold.text}
                  </td>
                  <td className="is-wk" style={{ color: "var(--wk-ink)", fontWeight: 500 }}>
                    <span className="wk-mark-yes">✓</span>
                    {row.warmKnock.text}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
};
