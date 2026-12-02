import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { HeroSquircles } from "./HeroSquircles";
import { BuilderGoalId } from "./LiveShowcaseTrack";
import { MotionCopyButton } from "./MotionCopyButton";
import { Magnetic, MouseDepthStage, SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

interface GoalPreset {
  id: BuilderGoalId;
  label: string;
  logo: string;
}

const GOAL_PRESETS: GoalPreset[] = [
  { id: "roles", label: "Startup Roles", logo: "./logos/ycombinator.svg" },
  { id: "oss", label: "Open-Source PRs", logo: "./logos/github.svg" },
  { id: "freelance", label: "Freelance Audits", logo: "./logos/gdocs.svg" },
  { id: "campus", label: "Campus & Grants", logo: "./logos/gmail.svg" },
];

interface HeroSceneProps {
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  selectedGoal: BuilderGoalId;
  onSelectGoal: (goal: BuilderGoalId) => void;
  onInspectBrief: () => void;
  onOpenDocs: () => void;
  repoSlug: string;
}

export const HeroScene: React.FC<HeroSceneProps> = ({
  selectedDomain,
  onSelectDomain,
  selectedGoal,
  onSelectGoal,
  onInspectBrief,
  onOpenDocs,
  repoSlug,
}) => {
  const heroRef = useRef<HTMLElement | null>(null);
  const mascotWrapRef = useRef<HTMLDivElement | null>(null);
  const brushRef = useRef<SVGPathElement | null>(null);
  const installPillRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [installMode, setInstallMode] = useState<"skill" | "cli">("skill");

  const installCommand =
    installMode === "skill" ? `npx skills add ${repoSlug}` : "uv tool install warmknock";

  // Ambient Ember breathing + periodic 2-tap plush warm knock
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

  // Hand-drawn brush underline entrance
  useEffect(() => {
    const path = brushRef.current;
    if (!path || reducedMotion || freezeSeconds !== null) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        path,
        { strokeDashoffset: 1 },
        { strokeDashoffset: 0, duration: 0.95, delay: 0.36, ease: "power3.out" }
      );
    });
    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  // Scrubbed Hero Wing Dispersion, Sky Scale & Ember Bridge (0vh -> 115vh)
  useEffect(() => {
    const hero = heroRef.current;
    if (!hero || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia();

      mm.add(
        {
          isDesktop: "(min-width: 900px)",
          isMobile: "(max-width: 899px)",
        },
        (context) => {
          const { isDesktop } = context.conditions as { isDesktop: boolean };
          const skyMedia = hero.querySelector<HTMLElement>("[data-hero-sky-media]");
          const emberBridge = hero.querySelector<HTMLElement>("[data-ember-bridge]");
          const heroCopy = hero.querySelector<HTMLElement>("[data-hero-copy]");
          const wingItems = gsap.utils.toArray<HTMLElement>("[data-wing-scrub]", hero);
          const mobileArc = hero.querySelector<HTMLElement>(".wk-squircle-mobile-arc");

          const tl = gsap.timeline({
            defaults: { ease: "none" },
            scrollTrigger: {
              trigger: hero,
              start: "top top",
              end: "bottom top",
              scrub: 0.4,
              refreshPriority: 50,
              invalidateOnRefresh: true,
            },
          });

          if (skyMedia) {
            tl.fromTo(
              skyMedia,
              { scale: 1, yPercent: 0 },
              { scale: isDesktop ? 1.12 : 1.06, yPercent: isDesktop ? 14 : 8, duration: 1 },
              0
            );
          }

          if (isDesktop && wingItems.length) {
            wingItems.forEach((item) => {
              const side = item.dataset.wingSide === "left" ? -1 : 1;
              const idx = Number(item.dataset.wingIndex || 0);
              const outwardX = side * (48 + (idx % 4) * 24);
              const liftYPercent = -(44 + idx * 9);
              const spinDeg = side * (6 + (idx % 3) * 4);
              tl.to(
                item,
                {
                  x: outwardX,
                  yPercent: liftYPercent,
                  rotation: spinDeg,
                  scale: 0.92,
                  duration: 1,
                },
                0
              );
            });
          }

          // Vertical-only lift on mobile so 390px viewport stays at 0px horizontal overflow
          if (!isDesktop && mobileArc) {
            tl.to(mobileArc, { y: -16, duration: 1 }, 0);
          }

          if (emberBridge) {
            tl.to(emberBridge, { y: isDesktop ? 42 : 18, scale: 1.04, duration: 1 }, 0);
          }

          if (heroCopy) {
            tl.to(heroCopy, { y: isDesktop ? -18 : -10, duration: 0.7 }, 0.3);
          }
        }
      );
    }, heroRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  return (
    <section ref={heroRef} className="wk-hero" aria-label="WarmKnock introduction">
      <div className="wk-hero-sky" aria-hidden="true">
        <div className="wk-hero-sky-media" data-hero-sky-media>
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
        </div>
      </div>

      <MouseDepthStage className="wk-hero-stage">
        <HeroSquircles />

        <div className="wk-hero-center">
          <div ref={mascotWrapRef} className="wk-mascot-hero-badge" data-ember-bridge>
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
                  width={62}
                  height={62}
                  loading="eager"
                  decoding="sync"
                  fetchPriority="high"
                />
              </picture>
            </div>
            <div className="wk-mascot-callout">
              <div className="wk-mascot-callout-top">
                OPEN-SOURCE MIT · CLI · 7-TOOL MCP · AGENT SKILL
              </div>
              <div className="wk-mascot-callout-sub">
                Ember · Local proof-first outreach companion
              </div>
            </div>
          </div>

          <div className="wk-hero-copy-block" data-hero-copy>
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
              Match your shipped systems to unclaimed 0-PR startup issues, compile a 1-page local
              Typst brief in ~80ms, and stage a 75-word Gmail draft you review by hand.
            </p>

            <form
              className="wk-target-bar-shell"
              onSubmit={(e) => {
                e.preventDefault();
                onInspectBrief();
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
                  placeholder="any-startup.com or github.com/org/repo"
                />
                <Magnetic strength={0.16}>
                  <button type="submit" className="wk-cta-3d">
                    <span>See how it works</span>
                    <span aria-hidden="true">↓</span>
                  </button>
                </Magnetic>
              </div>
            </form>

            <div className="wk-target-chips" role="group" aria-label="Choose your outreach goal">
              {GOAL_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  className={`wk-target-chip ${selectedGoal === preset.id ? "is-active" : ""}`}
                  onClick={() => {
                    onSelectGoal(preset.id);
                    onInspectBrief();
                  }}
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
            </div>

            <div className="wk-hero-install-row">
              <div
                ref={installPillRef}
                className="wk-hero-install-pill wk-cmd-shimmer-host"
              >
                <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
                <div className="wk-hero-install-modes" role="group" aria-label="Install method">
                  <button
                    type="button"
                    className={`wk-hero-mode-btn ${installMode === "skill" ? "is-active" : ""}`}
                    onClick={() => setInstallMode("skill")}
                  >
                    Skill
                  </button>
                  <button
                    type="button"
                    className={`wk-hero-mode-btn ${installMode === "cli" ? "is-active" : ""}`}
                    onClick={() => setInstallMode("cli")}
                  >
                    CLI
                  </button>
                </div>
                <code className="wk-hero-install-code" data-shimmer-code>
                  $ {installCommand}
                </code>
                <MotionCopyButton
                  text={installCommand}
                  variant="amber"
                  size="sm"
                  shimmerTargetRef={installPillRef}
                  ariaLabel="Copy install command"
                />
              </div>

              <div className="wk-hero-spec-facts">
                <span>✓ $0 extra API keys</span>
                <span aria-hidden="true">·</span>
                <span>✓ ~80ms offline Typst</span>
                <span aria-hidden="true">·</span>
                <span>✓ Draft-only Gmail lock</span>
                <span aria-hidden="true">·</span>
                <button
                  type="button"
                  className="wk-hero-docs-inline"
                  onClick={onOpenDocs}
                >
                  Read the docs →
                </button>
              </div>
            </div>
          </div>
        </div>
      </MouseDepthStage>
    </section>
  );
};
