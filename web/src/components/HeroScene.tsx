import React, { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { HeroSquircles } from "./HeroSquircles";
import { Magnetic, MouseDepthStage, ParallaxLayer, SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";
import { StudioView } from "../lib/studioApi";

interface TargetPreset {
  domain: string;
  label: string;
  logo: string;
}

const TARGET_PRESETS: TargetPreset[] = [
  { domain: "turso.tech", label: "turso.tech", logo: "./logos/turso.svg" },
  { domain: "linear.app", label: "linear.app", logo: "./logos/linear.svg" },
  { domain: "posthog.com", label: "posthog.com", logo: "./logos/posthog.svg" },
  { domain: "raycast.com", label: "raycast.com", logo: "./logos/raycast.svg" },
];

interface HeroSceneProps {
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  onWatchBrief: () => void;
  onOpenStudioView: (view: StudioView) => void;
}

export const HeroScene: React.FC<HeroSceneProps> = ({
  selectedDomain,
  onSelectDomain,
  onWatchBrief,
  onOpenStudioView,
}) => {
  const mascotWrapRef = useRef<HTMLDivElement | null>(null);
  const brushRef = useRef<SVGPathElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const wrap = mascotWrapRef.current;
    if (!wrap || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const character = wrap.querySelector<HTMLElement>("[data-ember-hero]");
      const rings = wrap.querySelectorAll<SVGCircleElement>(".knock-ring");

      if (character) {
        gsap.set(character, { transformOrigin: "50% 78%" });
        gsap.to(character, {
          y: -4.5,
          scaleY: 1.02,
          scaleX: 0.99,
          rotation: 1.1,
          duration: 2.3,
          repeat: -1,
          yoyo: true,
          ease: "sine.inOut",
        });
      }

      // Periodic 2-tap plush warm knock with concentric honey-gold ripple rings at (88%, 71%)
      const knockTl = gsap.timeline({ repeat: -1, repeatDelay: 2.9, delay: 0.9 });
      if (character) {
        knockTl
          .to(character, {
            x: 3.8,
            scaleX: 1.035,
            scaleY: 0.968,
            rotation: 2.4,
            duration: 0.11,
            ease: "power2.out",
          })
          .to(character, {
            x: 0.5,
            scaleX: 0.99,
            scaleY: 1.015,
            rotation: -0.6,
            duration: 0.12,
            ease: "power2.inOut",
          })
          .to(character, {
            x: 3.8,
            scaleX: 1.035,
            scaleY: 0.968,
            rotation: 2.4,
            duration: 0.11,
            ease: "power2.out",
          })
          .to(character, {
            x: 0,
            scaleX: 1,
            scaleY: 1,
            rotation: 0,
            duration: 0.24,
            ease: "power3.out",
          });
      }
      if (rings.length) {
        knockTl.fromTo(
          rings,
          { attr: { r: 6 }, opacity: 0.85, strokeWidth: 2.2 },
          {
            attr: { r: 24 },
            opacity: 0,
            strokeWidth: 0.6,
            duration: 0.95,
            stagger: 0.18,
            ease: "power2.out",
          },
          0.08
        );
      }
    }, mascotWrapRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  useEffect(() => {
    const path = brushRef.current;
    if (!path || reducedMotion || freezeSeconds !== null) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        path,
        { strokeDashoffset: 1 },
        { strokeDashoffset: 0, duration: 0.95, delay: 0.42, ease: "power3.out" }
      );
    });
    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  return (
    <section className="wk-hero" aria-label="WarmKnock introduction">
      <ParallaxLayer speed={0.12} className="wk-hero-sky">
        <picture>
          <source srcSet="./backdrops/hero-warm-sky.webp" type="image/webp" />
          <img
            src="./backdrops/hero-warm-sky.jpg"
            alt=""
            width={1600}
            height={720}
            loading="eager"
            decoding="sync"
            fetchPriority="high"
          />
        </picture>
      </ParallaxLayer>

      <MouseDepthStage className="wk-hero-stage">
        <HeroSquircles onPickDomain={onSelectDomain} />

        <div className="wk-hero-center">
          <div ref={mascotWrapRef} className="wk-mascot-hero-badge">
            <div className="wk-mascot-stage wk-mascot-glow">
              <svg
                className="wk-knock-rings"
                viewBox="0 0 56 56"
                fill="none"
                aria-hidden="true"
              >
                <circle
                  className="knock-ring"
                  cx="28"
                  cy="28"
                  r="14"
                  stroke="#D9822B"
                  strokeWidth="1.5"
                  opacity="0"
                />
                <circle
                  className="knock-ring"
                  cx="28"
                  cy="28"
                  r="20"
                  stroke="#C85A32"
                  strokeWidth="1.2"
                  opacity="0"
                />
              </svg>
              <picture data-ember-hero>
                <source srcSet="./mascot/mascot-knock.webp" type="image/webp" />
                <img
                  src="./mascot/mascot-knock.png"
                  alt="Ember, the WarmKnock mascot"
                  width={68}
                  height={68}
                  loading="eager"
                  decoding="sync"
                  fetchPriority="high"
                />
              </picture>
            </div>
            <div className="wk-mascot-callout">
              <div className="wk-mascot-callout-top">Ember · Local Outreach Companion</div>
              <div className="wk-mascot-callout-sub">
                Reads open repo issues · compiles 1-page Typst PDF · stages Gmail draft
              </div>
            </div>
          </div>

          <SplitHeadline
            as="h1"
            immediate
            className="wk-hero-h1"
            ariaLabel="Don't cold-blast founders. Give a warm knock with proof."
          >
            <SplitLine>Don&apos;t cold-blast founders.</SplitLine>
            <br />
            <SplitLine>
              Give a{" "}
              <span className="wk-warm-knock-em">
                warm knock
                <svg
                  className="wk-warm-brush"
                  viewBox="0 0 220 16"
                  fill="none"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                >
                  <path
                    ref={brushRef}
                    d="M4 11.5C58 5.2 146 4.4 216 10.2"
                    stroke="#C85A32"
                    strokeWidth="3.4"
                    strokeLinecap="round"
                    pathLength={1}
                    strokeDasharray={1}
                    strokeDashoffset={0}
                    filter="url(#hd-soft)"
                  />
                </svg>
              </span>{" "}
              with proof.
            </SplitLine>
          </SplitHeadline>

          <p className="wk-hero-lead">
            WarmKnock pairs your CV with live GitHub issues and HN launches, renders a 1-page
            local Typst architecture brief in ~80ms, and stages a 75-word note inside Gmail for
            your review.
          </p>

          <form
            className="wk-target-bar-shell"
            onSubmit={(e) => {
              e.preventDefault();
              onWatchBrief();
            }}
          >
            <div className="wk-target-bar-row">
              <span className="wk-target-prefix">$ warmknock target</span>
              <input
                type="text"
                className="wk-target-input"
                aria-label="Target startup domain"
                value={selectedDomain}
                onChange={(e) => onSelectDomain(e.target.value)}
                placeholder="turso.tech"
              />
              <Magnetic strength={0.16} cursorLabel="Preview">
                <button type="submit" className="wk-cta-3d">
                  <span>Watch live brief</span>
                  <span aria-hidden="true">→</span>
                </button>
              </Magnetic>
            </div>
          </form>

          <div className="wk-target-chips" role="group" aria-label="Sample startup targets">
            {TARGET_PRESETS.map((preset) => (
              <button
                key={preset.domain}
                type="button"
                className={`wk-target-chip ${
                  selectedDomain.trim().toLowerCase() === preset.domain ? "is-active" : ""
                }`}
                onClick={() => onSelectDomain(preset.domain)}
              >
                <img
                  src={preset.logo}
                  alt=""
                  width={16}
                  height={16}
                  loading="eager"
                  decoding="sync"
                />
                <span>{preset.label}</span>
              </button>
            ))}
            <button
              type="button"
              className="wk-target-chip"
              onClick={() => onOpenStudioView("triage")}
              style={{ borderColor: "var(--wk-amber-rim)", color: "var(--wk-terracotta-deep)" }}
            >
              <span>Open Triage Studio ↗</span>
            </button>
          </div>

          <div className="wk-trust-pills">
            <span className="wk-trust-pill">
              <span className="wk-trust-check" aria-hidden="true">✓</span>
              $0 extra API keys
            </span>
            <span className="wk-trust-pill">
              <span className="wk-trust-check" aria-hidden="true">✓</span>
              ~80ms local Typst PDF
            </span>
            <span className="wk-trust-pill">
              <span className="wk-trust-check" aria-hidden="true">✓</span>
              Never auto-sends
            </span>
          </div>
        </div>
      </MouseDepthStage>
    </section>
  );
};
