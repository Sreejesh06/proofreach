import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

interface SplitBeat {
  num: string;
  label: string;
  poseSrc: string;
  posePng: string;
  poseAlt: string;
}

const SPLIT_BEATS: SplitBeat[] = [
  {
    num: "01",
    label: "Portal Black Hole",
    poseSrc: "./mascot/mascot-scan.webp",
    posePng: "./mascot/mascot-scan.png",
    poseAlt: "Ember inspecting portal backlog",
  },
  {
    num: "02",
    label: "Template Sequence Fatigue",
    poseSrc: "./mascot/mascot-scan.webp",
    posePng: "./mascot/mascot-scan.png",
    poseAlt: "Ember scanning weak generic outreach",
  },
  {
    num: "03",
    label: "Unclaimed 0-PR Signal",
    poseSrc: "./mascot/mascot-stamp.webp",
    posePng: "./mascot/mascot-stamp.png",
    poseAlt: "Ember sealing 1-page Typst architecture proof",
  },
  {
    num: "04",
    label: "Working Proof Reply",
    poseSrc: "./mascot/mascot-deliver.webp",
    posePng: "./mascot/mascot-deliver.png",
    poseAlt: "Ember holding founder reply envelope",
  },
];

export const WhyWarmKnockStory: React.FC = () => {
  const sectionRef = useRef<HTMLElement | null>(null);
  const gridRef = useRef<HTMLDivElement | null>(null);
  const railFillRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [activeStep, setActiveStep] = useState<number>(0);

  useEffect(() => {
    const section = sectionRef.current;
    const grid = gridRef.current;
    if (!section || !grid || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      ScrollTrigger.create({
        trigger: grid,
        start: "top 26%",
        end: "bottom 74%",
        scrub: 0.35,
        refreshPriority: 40,
        invalidateOnRefresh: true,
        onUpdate: (self) => {
          if (railFillRef.current) {
            gsap.set(railFillRef.current, { scaleY: self.progress });
          }
          const idx = Math.min(3, Math.floor(self.progress * 4));
          setActiveStep((prev) => (prev === idx ? prev : idx));
        },
      });

      const cards = gsap.utils.toArray<HTMLElement>("[data-split-card]", grid);
      cards.forEach((card) => {
        gsap.fromTo(
          card,
          { y: 44, scale: 0.965, autoAlpha: 0.52 },
          {
            y: 0,
            scale: 1,
            autoAlpha: 1,
            ease: "none",
            scrollTrigger: {
              trigger: card,
              start: "top 93%",
              end: "top 52%",
              scrub: 0.4,
              refreshPriority: 40,
              invalidateOnRefresh: true,
            },
          }
        );
      });
    }, sectionRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  const currentBeat = SPLIT_BEATS[activeStep];

  return (
    <section
      id="why"
      ref={sectionRef}
      className="wk-split-section"
      aria-label="Why cold outreach gets ignored"
    >
      <div className="wk-container">
        <div ref={gridRef} className="wk-split-grid">
          {/* Left Sticky Thesis & Live Scroll-Progress Rail */}
          <div className="wk-split-left" data-split-sticky>
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              Why Cold Outreach Fails
            </span>

            <SplitHeadline
              as="h2"
              refreshPriority={40}
              className="wk-section-title"
              ariaLabel="Why cold outreach gets ignored."
            >
              <SplitLine>Why cold outreach</SplitLine>
              <br />
              <SplitLine>
                <em>gets ignored.</em>
              </SplitLine>
            </SplitHeadline>

            <p className="wk-split-thesis">
              Seed and Series A founders skip 1,200-applicant resume piles and template sequences.
              They reply to concise notes backed by working code.
            </p>

            <div className="wk-split-progress-box">
              <div className="wk-split-rail" aria-hidden="true">
                <div ref={railFillRef} className="wk-split-rail-fill" />
              </div>

              <div className="wk-split-step-meta">
                <div className="wk-split-step-count">
                  {currentBeat.num} / 04 · {currentBeat.label}
                </div>
                <div className="wk-split-step-dots" aria-hidden="true">
                  {SPLIT_BEATS.map((b, i) => (
                    <span
                      key={b.num}
                      className={`wk-split-dot ${activeStep === i ? "is-active" : ""}`}
                    />
                  ))}
                </div>
              </div>

              <div className="wk-split-ember-frame wk-mascot-glow">
                <picture key={currentBeat.poseSrc}>
                  <source srcSet={currentBeat.poseSrc} type="image/webp" />
                  <img
                    src={currentBeat.posePng}
                    alt={currentBeat.poseAlt}
                    width={54}
                    height={54}
                    loading="lazy"
                    decoding="async"
                  />
                </picture>
              </div>
            </div>
          </div>

          {/* Right Column: 4 Spacious Visual Scroll Contrast Cards */}
          <div className="wk-split-right">
            {/* Card 01 — Inbound ATS Pile */}
            <article className="wk-split-card wk-split-card-muted" data-split-card>
              <div data-velocity-item="0.35">
                <div className="wk-split-card-top">
                  <span className="wk-split-card-kicker">01 · Inbound ATS Queue · 1,284 Applicants</span>
                  <span className="wk-pill-coral">Avg review: 6 sec</span>
                </div>

                <h3 className="wk-split-card-title">Buried in an unread portal backlog</h3>
                <p className="wk-split-card-desc">
                  Strong systems projects look identical to 1,200 PDF resumes when submitted cold
                  through a generic careers form.
                </p>

                <div className="wk-portal-list" aria-label="Applicant tracking queue">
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
                    <span>#848 · +436 unreviewed applicants below</span>
                    <span>Auto-archived</span>
                  </div>
                </div>
              </div>
            </article>

            {/* Card 02 — Generic AI Sequences Burn Trust */}
            <article className="wk-split-card wk-split-card-muted" data-split-card>
              <div data-velocity-item="0.35">
                <div className="wk-split-card-top">
                  <span className="wk-split-card-kicker">02 · Generic LLM Cold Blasts</span>
                  <span className="wk-pill-coral">Archived in 1.8s</span>
                </div>

                <h3 className="wk-split-card-title">Homepage flattery signals zero engineering depth</h3>
                <p className="wk-split-card-desc">
                  Paid sequencing tools charge $99/mo to paraphrase press releases, risking domain
                  reputation without naming a single repository bottleneck.
                </p>

                <div className="wk-bad-blast-box">
                  <div className="wk-bad-blast-line">
                    &ldquo;<span className="wk-strike-phrase">Saw your recent funding announcement and loved your mission.</span>{" "}
                    I have Python and React experience and{" "}
                    <span className="wk-strike-phrase">attached my two-page resume for any open roles.</span>&rdquo;
                  </div>
                  <div className="wk-bad-blast-tags">
                    <span>× Zero repo codepaths</span>
                    <span>× Fits 500 random startups</span>
                    <span>× Bulk sequence risk</span>
                  </div>
                </div>
              </div>
            </article>

            {/* Card 03 — Unclaimed 0-PR Repo Friction */}
            <article className="wk-split-card" data-split-card>
              <div data-velocity-item="0.35">
                <div className="wk-split-card-top">
                  <span className="wk-split-card-kicker">03 · Unclaimed 0-PR Bottleneck Match</span>
                  <span className="wk-pill-amber">$0 Extra API Keys</span>
                </div>

                <h3 className="wk-split-card-title">Start from live code friction nobody owns yet</h3>
                <p className="wk-split-card-desc">
                  WarmKnock scans public GitHub issues and Show HN launches, filters for tickets
                  with 0 competing pull requests, and pairs them with real work from your CV.
                </p>

                <div className="wk-match-pair">
                  <div className="wk-match-row">
                    <span className="wk-match-badge">Open Repo Signal</span>
                    <code>kestrel-hq/core#142 · 0 open PRs · duplicate webhook retry on 502</code>
                  </div>
                  <div className="wk-match-row">
                    <span className="wk-match-badge is-slate">CV Proof Allowlist</span>
                    <code>Idempotent retry queue · 0 duplicate deliveries under timeout test</code>
                  </div>
                </div>
              </div>
            </article>

            {/* Card 04 — Working Proof Earns the Reply */}
            <article className="wk-split-card wk-split-card-highlight" data-split-card>
              <div data-velocity-item="0.35">
                <div className="wk-reply-header">
                  <div className="wk-reply-sender">
                    <div className="wk-reply-avatar">
                      <img
                        src="./logos/ycombinator.svg"
                        alt="Seed founder"
                        width={24}
                        height={24}
                        loading="lazy"
                        decoding="async"
                      />
                    </div>
                    <div>
                      <div style={{ fontWeight: 700, fontSize: 15, color: "var(--wk-ink)" }}>
                        Kiran Rao · Co-founder &amp; CTO
                      </div>
                      <div
                        style={{
                          fontFamily: "var(--font-mono)",
                          fontSize: 11.5,
                          color: "var(--wk-ink-muted)",
                        }}
                      >
                        Re: Kestrel duplicate webhook callback on 502 retry (#142)
                      </div>
                    </div>
                  </div>

                  <span className="wk-pill-amber">Replied in 4h</span>
                </div>

                <p className="wk-reply-quote">
                  &ldquo;Read your 1-page note and ran your local reproduction against issue 142.
                  Super clean catch. Are you free Thursday at 11am EST to walk our backend team
                  through your idempotency key fix?&rdquo;
                </p>

                <div className="wk-reply-attachment-bar">
                  <div style={{ display: "inline-flex", alignItems: "center", gap: 9 }}>
                    <span className="wk-seal-dot" aria-hidden="true">
                      ✦
                    </span>
                    <span style={{ fontFamily: "var(--font-mono)", fontSize: 12 }}>
                      kestrel-brief.pdf · 46 KB · 78ms local Typst
                    </span>
                  </div>

                  <span className="wk-mascot-glow">
                    <picture>
                      <source srcSet="./mascot/mascot-deliver.webp" type="image/webp" />
                      <img
                        src="./mascot/mascot-deliver.png"
                        alt="Ember WarmKnock mascot"
                        width={36}
                        height={36}
                        loading="lazy"
                        decoding="async"
                        style={{ position: "relative", zIndex: 1 }}
                      />
                    </picture>
                  </span>
                </div>
              </div>
            </article>
          </div>
        </div>
      </div>
    </section>
  );
};
