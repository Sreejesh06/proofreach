import React, { useEffect, useRef, useState } from "react";
import { ClipImage, RevealGroup, SplitHeadline, SplitLine } from "../motion/primitives";

export const HowItWorksBento: React.FC = () => {
  const sectionRef = useRef<HTMLElement | null>(null);
  const [inView, setInView] = useState(true);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), {
      threshold: 0.12,
    });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <section
      id="how-it-works"
      ref={sectionRef}
      className={`wk-bento-section ${inView ? "is-inview" : ""}`}
    >
      <div className="wk-container">
        <span className="wk-eyebrow">
          <span className="wk-eyebrow-dot" />
          Four Deterministic Steps
        </span>
        <SplitHeadline
          as="h2"
          className="wk-section-title"
          ariaLabel="Local from CV parse to Gmail draft."
        >
          <SplitLine>
            Local from CV parse to <em>Gmail draft.</em>
          </SplitLine>
        </SplitHeadline>
        <p className="wk-section-sub">
          No third-party outreach cloud holds your resume or OAuth tokens. SQLite WAL state,
          Typst brief rendering, and prose checks stay inside your local workspace.
        </p>

        <RevealGroup className="wk-bento-grid" stagger={0.09}>
          {/* Step 1 */}
          <article className="wk-bento-card" data-reveal-item>
            <ClipImage className="wk-bento-art">
              <img
                src="./backdrops/step-warm-1.webp"
                alt=""
                width={640}
                height={360}
                loading="lazy"
                decoding="async"
                className="wk-bento-backdrop"
              />
              <div className="wk-bento-widget">
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginBottom: 8,
                    fontFamily: "var(--font-mono)",
                    fontSize: 11.5,
                  }}
                >
                  <span style={{ fontWeight: 600 }}>cv_systems_2026.pdf</span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: 999,
                      background: "var(--wk-amber-bg)",
                      border: "1px solid var(--wk-amber-rim)",
                      color: "var(--wk-amber-ink)",
                    }}
                  >
                    ✓ Allowlist Locked
                  </span>
                </div>
                <div
                  className="wk-micro-anim wk-anim-sweep"
                  style={{
                    height: 6,
                    borderRadius: 999,
                    background: "linear-gradient(90deg, #F4ECE1, #C85A32, #D9822B)",
                    marginBottom: 8,
                  }}
                />
                <div
                  style={{
                    fontFamily: "var(--font-mono)",
                    fontSize: 11,
                    color: "var(--wk-ink-soft)",
                  }}
                >
                  Extracted: Rust WAL relay · Go webhook lease · p99 bench
                </div>
              </div>
            </ClipImage>

            <div className="wk-bento-body">
              <div className="wk-bento-step-num">Step 01 · Profile &amp; SSRF Guard</div>
              <h3 className="wk-bento-title">Index your real shipped systems</h3>
              <p style={{ margin: 0, color: "var(--wk-ink-soft)", fontSize: 14.5 }}>
                Point WarmKnock at your PDF resume once. Outbound fetches validate DNS answers
                and block loopback, link-local, and RFC1918 private ranges before opening any
                socket.
              </p>
            </div>
          </article>

          {/* Step 2 */}
          <article className="wk-bento-card" data-reveal-item>
            <ClipImage className="wk-bento-art">
              <img
                src="./backdrops/step-warm-2.webp"
                alt=""
                width={640}
                height={360}
                loading="lazy"
                decoding="async"
                className="wk-bento-backdrop"
              />
              <div
                className="wk-bento-widget"
                style={{ display: "flex", alignItems: "center", gap: 12 }}
              >
                <div
                  style={{
                    position: "relative",
                    width: 48,
                    height: 48,
                    borderRadius: 999,
                    border: "1px dashed rgba(200,90,50,0.45)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexShrink: 0,
                  }}
                >
                  <div
                    className="wk-micro-anim wk-anim-radar"
                    style={{
                      position: "absolute",
                      inset: 3,
                      borderRadius: 999,
                      borderTop: "2px solid #D9822B",
                    }}
                  />
                  <picture>
                    <source srcSet="./mascot/mascot-scan.webp" type="image/webp" />
                    <img
                      src="./mascot/mascot-scan.png"
                      alt="Ember scanning open issues"
                      width={32}
                      height={32}
                      loading="lazy"
                      decoding="async"
                    />
                  </picture>
                </div>

                <div style={{ minWidth: 0 }}>
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontSize: 11.5,
                      fontWeight: 600,
                      color: "var(--wk-terracotta-deep)",
                    }}
                  >
                    libsql#819 · 0 open PRs
                  </div>
                  <div style={{ fontSize: 12.5, color: "var(--wk-ink-soft)" }}>
                    Skips crowded issues that already have active pull requests
                  </div>
                </div>
              </div>
            </ClipImage>

            <div className="wk-bento-body">
              <div className="wk-bento-step-num">Step 02 · Unclaimed Signal Triage</div>
              <h3 className="wk-bento-title">Find live bottlenecks with 0 open PRs</h3>
              <p style={{ margin: 0, color: "var(--wk-ink-soft)", fontSize: 14.5 }}>
                Scans public GitHub repositories, changelogs, and Show HN threads, filtering out
                stale tickets and issues already claimed by another contributor.
              </p>
            </div>
          </article>

          {/* Step 3 */}
          <article className="wk-bento-card" data-reveal-item>
            <ClipImage className="wk-bento-art">
              <img
                src="./backdrops/step-warm-3.webp"
                alt=""
                width={640}
                height={360}
                loading="lazy"
                decoding="async"
                className="wk-bento-backdrop"
              />
              <div className="wk-bento-widget">
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginBottom: 8,
                  }}
                >
                  <span style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, fontWeight: 600 }}>
                    Local Typst Compiler
                  </span>
                  <span
                    className="wk-micro-anim wk-anim-stamp"
                    style={{
                      padding: "2px 9px",
                      borderRadius: 999,
                      background: "var(--wk-terracotta)",
                      color: "var(--wk-cream)",
                      fontFamily: "var(--font-mono)",
                      fontSize: 11,
                      fontWeight: 600,
                    }}
                  >
                    78ms · 1 Page
                  </span>
                </div>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "1fr 1fr",
                    gap: 6,
                    fontFamily: "var(--font-mono)",
                    fontSize: 10.5,
                  }}
                >
                  <div
                    style={{
                      padding: "5px 8px",
                      borderRadius: 8,
                      background: "var(--wk-almond)",
                    }}
                  >
                    Stripe RFC · Linear
                  </div>
                  <div
                    style={{
                      padding: "5px 8px",
                      borderRadius: 8,
                      background: "var(--wk-almond)",
                    }}
                  >
                    Academic · Matrix
                  </div>
                </div>
              </div>
            </ClipImage>

            <div className="wk-bento-body">
              <div className="wk-bento-step-num">Step 03 · ~80ms Typst Brief</div>
              <h3 className="wk-bento-title">Compile a crisp 1-page vector PDF</h3>
              <p style={{ margin: 0, color: "var(--wk-ink-soft)", fontSize: 14.5 }}>
                Generates a single-page architecture note in Stripe RFC, Linear Minimal,
                Academic Systems, or Arch Matrix layout with strict single-page overflow checks.
              </p>
            </div>
          </article>

          {/* Step 4 */}
          <article className="wk-bento-card" data-reveal-item>
            <ClipImage className="wk-bento-art">
              <img
                src="./backdrops/step-warm-4.webp"
                alt=""
                width={640}
                height={360}
                loading="lazy"
                decoding="async"
                className="wk-bento-backdrop"
              />
              <div
                className="wk-bento-widget"
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 12,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <img
                    src="./logos/gmail.svg"
                    alt="Gmail"
                    width={26}
                    height={26}
                    loading="lazy"
                    decoding="async"
                  />
                  <div>
                    <div style={{ fontSize: 12.5, fontWeight: 700 }}>users.drafts.create</div>
                    <div
                      style={{
                        fontFamily: "var(--font-mono)",
                        fontSize: 10.5,
                        color: "var(--wk-ink-muted)",
                      }}
                    >
                      Daily cap: 4 / 15 drafts · 0 auto-sent
                    </div>
                  </div>
                </div>
                <span
                  style={{
                    padding: "4px 9px",
                    borderRadius: 999,
                    background: "var(--wk-slate-bg)",
                    border: "1px solid var(--wk-slate-rim)",
                    color: "var(--wk-slate)",
                    fontFamily: "var(--font-mono)",
                    fontSize: 10.5,
                    fontWeight: 600,
                  }}
                >
                  Human Send
                </span>
              </div>
            </ClipImage>

            <div className="wk-bento-body">
              <div className="wk-bento-step-num">Step 04 · Draft-Only Delivery</div>
              <h3 className="wk-bento-title">Review in Triage Studio and send yourself</h3>
              <p style={{ margin: 0, color: "var(--wk-ink-soft)", fontSize: 14.5 }}>
                WarmKnock has zero background send codepaths. Every note passes linear-time
                prose checks, stages as a Gmail draft, and waits for your manual inspection.
              </p>
            </div>
          </article>
        </RevealGroup>
      </div>
    </section>
  );
};
