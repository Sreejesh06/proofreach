import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { Magnetic } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

interface WarmFooterProps {
  repoSlug: string;
  authorName?: string;
}

export const WarmFooter: React.FC<WarmFooterProps> = ({
  repoSlug,
  authorName = "WarmKnock Contributors",
}) => {
  const footerRef = useRef<HTMLElement | null>(null);
  const wordmarkRef = useRef<HTMLDivElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const { scrollToTarget, reducedMotion, freezeSeconds } = useMotion();

  const [copiedFooterCmd, setCopiedFooterCmd] = useState<boolean>(false);

  useEffect(() => {
    const footer = footerRef.current;
    const wordmark = wordmarkRef.current;
    if (!footer || !wordmark || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        wordmark,
        { y: 38, scale: 0.95, autoAlpha: 0.55 },
        {
          y: 0,
          scale: 1,
          autoAlpha: 1,
          ease: "none",
          scrollTrigger: {
            trigger: footer,
            start: "top 92%",
            end: "bottom bottom",
            scrub: 0.4,
            refreshPriority: 0,
            invalidateOnRefresh: true,
          },
        }
      );
    }, footerRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  const handlePointerMove = (e: React.PointerEvent<HTMLElement>) => {
    const el = footerRef.current;
    if (!el) return;
    const clientX = e.clientX;
    const clientY = e.clientY;
    if (rafRef.current !== null) return;
    rafRef.current = window.requestAnimationFrame(() => {
      rafRef.current = null;
      const rect = el.getBoundingClientRect();
      const xPct = (((clientX - rect.left) / Math.max(1, rect.width)) * 100).toFixed(1);
      const yPct = (((clientY - rect.top) / Math.max(1, rect.height)) * 100).toFixed(1);
      el.style.setProperty("--lantern-x", `${xPct}%`);
      el.style.setProperty("--lantern-y", `${yPct}%`);
    });
  };

  const handleCopyCli = () => {
    navigator.clipboard?.writeText("uv tool install warmknock").catch(() => {});
    setCopiedFooterCmd(true);
    setTimeout(() => setCopiedFooterCmd(false), 1400);
  };

  return (
    <footer
      id="footer"
      ref={footerRef}
      className="wk-footer"
      onPointerMove={handlePointerMove}
      aria-label="WarmKnock open-source footer"
    >
      <div className="wk-footer-lantern" aria-hidden="true" />

      <div className="wk-container">
        {/* Top Open-Source Install & Star CTA Row */}
        <div className="wk-footer-cta-bar">
          <div className="wk-footer-cta-left">
            <span className="wk-mascot-glow">
              <picture>
                <source srcSet="./mascot/mascot-deliver.webp" type="image/webp" />
                <img
                  src="./mascot/mascot-deliver.png"
                  alt="Ember, the WarmKnock mascot"
                  width={52}
                  height={52}
                  loading="lazy"
                  decoding="async"
                  style={{ position: "relative", zIndex: 1 }}
                />
              </picture>
            </span>
            <div>
              <div className="wk-footer-cta-title">WarmKnock is open source.</div>
              <div className="wk-footer-cta-sub">
                MIT licensed · Local SQLite WAL · Offline Typst briefs · Draft-only Gmail lock
              </div>
            </div>
          </div>

          <div className="wk-footer-cta-actions">
            <button type="button" className="wk-footer-copy-pill" onClick={handleCopyCli}>
              <code>$ uv tool install warmknock</code>
              <span>{copiedFooterCmd ? "✓ Copied" : "Copy"}</span>
            </button>

            <Magnetic strength={0.2} cursorLabel="GitHub">
              <a
                href={`https://github.com/${repoSlug}`}
                target="_blank"
                rel="noreferrer"
                className="wk-footer-star-btn"
              >
                <span>Star on GitHub</span>
                <span aria-hidden="true">↗</span>
              </a>
            </Magnetic>
          </div>
        </div>

        {/* Clean 3-Column Open-Source Directory */}
        <div className="wk-footer-top">
          <div>
            <div className="wk-footer-col-label">WarmKnock</div>
            <p className="wk-footer-summary">
              Turn your shipped systems and unclaimed startup repository issues into a 1-page
              local Typst brief and a 75-word Gmail draft you review by hand.
            </p>
          </div>

          <div>
            <div className="wk-footer-col-label">Navigate</div>
            <div className="wk-footer-links">
              <button type="button" onClick={() => scrollToTarget("#why")}>
                Why Outreach Gets Ignored
              </button>
              <button type="button" onClick={() => scrollToTarget("#showcase")}>
                1-Page Briefs &amp; Playbooks
              </button>
              <button type="button" onClick={() => scrollToTarget("#architecture")}>
                Local-First Architecture
              </button>
              <button type="button" onClick={() => scrollToTarget("#anatomy")}>
                76-Word Email Anatomy
              </button>
              <button type="button" onClick={() => scrollToTarget("#faq")}>
                Guardrails &amp; FAQ
              </button>
            </div>
          </div>

          <div>
            <div className="wk-footer-col-label">Open Source</div>
            <div className="wk-footer-links">
              <a href={`https://github.com/${repoSlug}`} target="_blank" rel="noreferrer">
                GitHub Repository ↗
              </a>
              <a href={`https://github.com/${repoSlug}#readme`} target="_blank" rel="noreferrer">
                Quickstart &amp; Documentation ↗
              </a>
              <span className="wk-footer-mono-line">npx skills add {repoSlug}</span>
              <span className="wk-footer-mono-line">uvx --from warmknock warmknock-mcp</span>
            </div>
          </div>
        </div>

        <div ref={wordmarkRef} className="wk-footer-monument" aria-hidden="true">
          <span>WARMKNOCK IS</span>
          <span>OPEN SOURCE</span>
        </div>

        <div className="wk-footer-bottom">
          <span>MIT License · Copyright © 2026 {authorName}</span>
          <span>Draft-only Gmail guardrail · Local SQLite WAL · Offline SIL OFL Fonts</span>
        </div>
      </div>
    </footer>
  );
};
