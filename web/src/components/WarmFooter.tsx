import React, { useRef } from "react";
import { StudioView } from "../lib/studioApi";
import { useMotion } from "../motion/MotionContext";

interface WarmFooterProps {
  repoSlug: string;
  authorName?: string;
  onSelectView: (view: StudioView) => void;
}

export const WarmFooter: React.FC<WarmFooterProps> = ({
  repoSlug,
  authorName = "WarmKnock Contributors",
  onSelectView,
}) => {
  const footerRef = useRef<HTMLElement | null>(null);
  const { scrollToTarget } = useMotion();

  const handlePointerMove = (e: React.PointerEvent<HTMLElement>) => {
    const el = footerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const xPct = (((e.clientX - rect.left) / rect.width) * 100).toFixed(1);
    const yPct = (((e.clientY - rect.top) / rect.height) * 100).toFixed(1);
    el.style.setProperty("--lantern-x", `${xPct}%`);
    el.style.setProperty("--lantern-y", `${yPct}%`);
  };

  return (
    <footer
      ref={footerRef}
      className="wk-footer"
      onPointerMove={handlePointerMove}
      aria-label="WarmKnock footer"
    >
      <div className="wk-footer-lantern" aria-hidden="true" />

      <div className="wk-container">
        <div className="wk-footer-top">
          <div>
            <div style={{ display: "inline-flex", alignItems: "center", gap: 12, marginBottom: 12 }}>
              <span className="wk-mascot-glow">
                <picture>
                  <source srcSet="./mascot/mascot-deliver.webp" type="image/webp" />
                  <img
                    src="./mascot/mascot-deliver.png"
                    alt="Ember, the WarmKnock mascot"
                    width={46}
                    height={46}
                    loading="lazy"
                    decoding="async"
                    style={{ position: "relative", zIndex: 1 }}
                  />
                </picture>
              </span>
              <div>
                <div style={{ fontFamily: "var(--font-serif)", fontSize: "1.55rem", lineHeight: 1 }}>
                  WarmKnock
                </div>
                <div
                  style={{
                    fontFamily: "var(--font-mono)",
                    fontSize: 11,
                    color: "#F8CE97",
                    marginTop: 3,
                  }}
                >
                  Local Proof-Backed Outreach · MIT
                </div>
              </div>
            </div>
            <p
              style={{
                margin: 0,
                maxWidth: 340,
                fontSize: 13.5,
                lineHeight: 1.6,
                color: "var(--wk-mocha-muted)",
              }}
            >
              Turn your real systems work and public startup engineering bottlenecks into a
              1-page local Typst brief and a draft-only Gmail note.
            </p>
          </div>

          <div>
            <div
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 11,
                textTransform: "uppercase",
                letterSpacing: "0.05em",
                color: "#F8CE97",
                marginBottom: 10,
              }}
            >
              Product Tour
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13.5 }}>
              <button
                type="button"
                onClick={() => {
                  onSelectView("overview");
                  setTimeout(() => scrollToTarget("#live-brief"), 50);
                }}
                style={{
                  background: "transparent",
                  border: 0,
                  padding: 0,
                  textAlign: "left",
                  color: "var(--wk-mocha-muted)",
                  cursor: "pointer",
                }}
              >
                3-Act Live Brief Reel
              </button>
              <button
                type="button"
                onClick={() => {
                  onSelectView("overview");
                  setTimeout(() => scrollToTarget("#how-it-works"), 50);
                }}
                style={{
                  background: "transparent",
                  border: 0,
                  padding: 0,
                  textAlign: "left",
                  color: "var(--wk-mocha-muted)",
                  cursor: "pointer",
                }}
              >
                How WarmKnock Works
              </button>
              <button
                type="button"
                onClick={() => {
                  onSelectView("overview");
                  setTimeout(() => scrollToTarget("#anatomy"), 50);
                }}
                style={{
                  background: "transparent",
                  border: 0,
                  padding: 0,
                  textAlign: "left",
                  color: "var(--wk-mocha-muted)",
                  cursor: "pointer",
                }}
              >
                76-Word Email Anatomy
              </button>
            </div>
          </div>

          <div>
            <div
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 11,
                textTransform: "uppercase",
                letterSpacing: "0.05em",
                color: "#F8CE97",
                marginBottom: 10,
              }}
            >
              Local Studio
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13.5 }}>
              <button
                type="button"
                onClick={() => onSelectView("triage")}
                style={{
                  background: "transparent",
                  border: 0,
                  padding: 0,
                  textAlign: "left",
                  color: "var(--wk-mocha-muted)",
                  cursor: "pointer",
                }}
              >
                Triage Queue &amp; PDF Brief
              </button>
              <button
                type="button"
                onClick={() => onSelectView("pipeline")}
                style={{
                  background: "transparent",
                  border: 0,
                  padding: 0,
                  textAlign: "left",
                  color: "var(--wk-mocha-muted)",
                  cursor: "pointer",
                }}
              >
                Stage Pipeline Board
              </button>
              <button
                type="button"
                onClick={() => onSelectView("lint")}
                style={{
                  background: "transparent",
                  border: 0,
                  padding: 0,
                  textAlign: "left",
                  color: "var(--wk-mocha-muted)",
                  cursor: "pointer",
                }}
              >
                O(N) Draft Prose Linter
              </button>
            </div>
          </div>

          <div>
            <div
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 11,
                textTransform: "uppercase",
                letterSpacing: "0.05em",
                color: "#F8CE97",
                marginBottom: 10,
              }}
            >
              Open Source
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 13.5 }}>
              <a
                href={`https://github.com/${repoSlug}`}
                target="_blank"
                rel="noreferrer"
                style={{ color: "var(--wk-mocha-muted)" }}
              >
                GitHub Repository ↗
              </a>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--wk-mocha-muted)" }}>
                uv tool install warmknock
              </span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--wk-mocha-muted)" }}>
                warmknock-mcp · stdio
              </span>
            </div>
          </div>
        </div>

        <div className="wk-footer-wordmark" aria-hidden="true">
          WarmKnock
        </div>

        <div className="wk-footer-bottom">
          <span>MIT License · Copyright © 2026 {authorName}</span>
          <span>Draft-only Gmail guardrail · Local SQLite WAL · Offline SIL OFL Fonts</span>
        </div>
      </div>
    </footer>
  );
};
