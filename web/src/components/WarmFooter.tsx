import React, { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useMotion } from "../motion/MotionContext";
import { GitHubRepoActions } from "./GitHubRepoActions";
import { MotionCopyButton } from "./MotionCopyButton";

gsap.registerPlugin(ScrollTrigger);

interface WarmFooterProps {
  repoSlug: string;
  authorName?: string;
  onNavigateHome?: (sectionHref?: string) => void;
  onNavigateDocs?: () => void;
}

export const WarmFooter: React.FC<WarmFooterProps> = ({
  repoSlug,
  authorName = "WarmKnock Contributors",
  onNavigateHome,
  onNavigateDocs,
}) => {
  const footerRef = useRef<HTMLElement | null>(null);
  const wordmarkRef = useRef<HTMLDivElement | null>(null);
  const footerCmdRef = useRef<HTMLDivElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const { scrollToTarget, reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const footer = footerRef.current;
    const wordmark = wordmarkRef.current;
    if (!footer || !wordmark || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        wordmark,
        { y: 38, scale: 0.95, autoAlpha: 0.72 },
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
        {/* Top Open-Source Install, Star & Sponsor CTA Row */}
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
            <div
              ref={footerCmdRef}
              className="wk-footer-copy-pill wk-cmd-shimmer-host"
            >
              <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
              <code data-shimmer-code>$ uv tool install warmknock</code>
              <MotionCopyButton
                text="uv tool install warmknock"
                variant="mocha"
                size="sm"
                shimmerTargetRef={footerCmdRef}
                ariaLabel="Copy CLI install command"
              />
            </div>

            <GitHubRepoActions repoSlug={repoSlug} variant="footer" />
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
              <button
                type="button"
                onClick={() => (onNavigateHome ? onNavigateHome("#why") : scrollToTarget("#why"))}
              >
                Why Outreach Gets Ignored
              </button>
              <button
                type="button"
                onClick={() =>
                  onNavigateHome ? onNavigateHome("#showcase") : scrollToTarget("#showcase")
                }
              >
                1-Page Briefs &amp; Playbooks
              </button>
              <button
                type="button"
                onClick={() =>
                  onNavigateHome
                    ? onNavigateHome("#architecture")
                    : scrollToTarget("#architecture")
                }
              >
                Local-First Architecture
              </button>
              <button
                type="button"
                onClick={() =>
                  onNavigateHome ? onNavigateHome("#anatomy") : scrollToTarget("#anatomy")
                }
              >
                76-Word Email Anatomy
              </button>
              <button
                type="button"
                onClick={() => (onNavigateHome ? onNavigateHome("#faq") : scrollToTarget("#faq"))}
              >
                Guardrails &amp; FAQ
              </button>
              <button type="button" onClick={() => onNavigateDocs?.()}>
                Documentation &amp; CLI Manual →
              </button>
            </div>
          </div>

          <div>
            <div className="wk-footer-col-label">Open Source</div>
            <div className="wk-footer-links">
              <a href={`https://github.com/${repoSlug}`} target="_blank" rel="noreferrer">
                GitHub Repository ↗
              </a>
              <a
                href={`https://github.com/${repoSlug}/blob/main/docs/USER_GUIDE.md`}
                target="_blank"
                rel="noreferrer"
              >
                GitHub User Guide (MD) ↗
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
