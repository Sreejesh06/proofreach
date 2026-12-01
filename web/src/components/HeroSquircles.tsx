import React, { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { useMotion } from "../motion/MotionContext";

export interface BrandLogoSpec {
  id: string;
  label: string;
  src: string;
  left?: string;
  right?: string;
  top: string;
  depth: number;
  rotate: number;
  mobileArc?: boolean;
}

export const HERO_BRAND_LOGOS: BrandLogoSpec[] = [
  // Left wing (7): Coding agents & dev sources
  {
    id: "github",
    label: "GitHub Open Issues",
    src: "./logos/github.svg",
    left: "2.2%",
    top: "8%",
    depth: 0.032,
    rotate: -5,
    mobileArc: true,
  },
  {
    id: "claude",
    label: "Claude Code",
    src: "./logos/claude.svg",
    left: "9.5%",
    top: "23%",
    depth: 0.045,
    rotate: 4,
    mobileArc: true,
  },
  {
    id: "gemini",
    label: "Gemini CLI",
    src: "./logos/gemini.svg",
    left: "1.8%",
    top: "40%",
    depth: 0.028,
    rotate: -3,
    mobileArc: true,
  },
  {
    id: "cursor",
    label: "Cursor",
    src: "./logos/cursor.svg",
    left: "10.8%",
    top: "56%",
    depth: 0.042,
    rotate: 5,
    mobileArc: true,
  },
  {
    id: "openai",
    label: "OpenAI Codex",
    src: "./logos/openai.svg",
    left: "3.2%",
    top: "71%",
    depth: 0.026,
    rotate: -4,
  },
  {
    id: "vscode",
    label: "VS Code",
    src: "./logos/vscode.svg",
    left: "12.4%",
    top: "83%",
    depth: 0.036,
    rotate: 3,
  },
  {
    id: "notion",
    label: "Notion Notes",
    src: "./logos/notion.svg",
    left: "16.5%",
    top: "11%",
    depth: 0.024,
    rotate: -4,
  },

  // Right wing (7): Agents, launch feeds & output workspaces
  {
    id: "gmail",
    label: "Gmail Safe Drafts",
    src: "./logos/gmail.svg",
    right: "2.4%",
    top: "9%",
    depth: 0.034,
    rotate: 5,
    mobileArc: true,
  },
  {
    id: "ycombinator",
    label: "YC Launch Feeds",
    src: "./logos/ycombinator.svg",
    right: "10.2%",
    top: "24%",
    depth: 0.044,
    rotate: -4,
    mobileArc: true,
  },
  {
    id: "windsurf",
    label: "Windsurf",
    src: "./logos/windsurf.svg",
    right: "1.8%",
    top: "41%",
    depth: 0.03,
    rotate: 4,
    mobileArc: true,
  },
  {
    id: "copilot",
    label: "GitHub Copilot",
    src: "./logos/copilot.svg",
    right: "10.6%",
    top: "57%",
    depth: 0.04,
    rotate: -5,
  },
  {
    id: "zed",
    label: "Zed Editor",
    src: "./logos/zed.svg",
    right: "3.0%",
    top: "72%",
    depth: 0.028,
    rotate: 4,
  },
  {
    id: "cloudflare",
    label: "Local-First & Zero Cloud Lock",
    src: "./logos/cloudflare.svg",
    right: "12.2%",
    top: "84%",
    depth: 0.035,
    rotate: -3,
  },
  {
    id: "gdocs",
    label: "Google Docs Call Prep",
    src: "./logos/gdocs.svg",
    right: "16.4%",
    top: "11%",
    depth: 0.025,
    rotate: 4,
  },
];

export const HeroSquircles: React.FC = () => {
  const wingsRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const el = wingsRef.current;
    if (!el || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const floaters = el.querySelectorAll<HTMLElement>("[data-squircle-float]");
      floaters.forEach((node, idx) => {
        gsap.to(node, {
          y: idx % 2 === 0 ? -7 : 7,
          duration: 3.1 + (idx % 5) * 0.45,
          repeat: -1,
          yoyo: true,
          ease: "sine.inOut",
          delay: (idx % 4) * 0.25,
        });
      });
    }, wingsRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  const mobileArcLogos = HERO_BRAND_LOGOS.filter((b) => b.mobileArc);

  return (
    <>
      {/* Desktop 14-logo dual wings with 4-layer non-colliding transform wrappers */}
      <div ref={wingsRef} className="wk-squircle-wings" aria-hidden="true">
        {HERO_BRAND_LOGOS.map((brand, idx) => (
          <div
            key={brand.id}
            className="wk-squircle-wing-item"
            data-wing-scrub
            data-wing-side={brand.left ? "left" : "right"}
            data-wing-index={idx % 7}
            style={{
              left: brand.left,
              right: brand.right,
              top: brand.top,
            }}
          >
            <div data-mouse-depth={brand.depth}>
              <div data-velocity-item="0.85">
                <div data-squircle-float style={{ transform: `rotate(${brand.rotate}deg)` }}>
                  <div className="wk-squircle">
                    <img
                      src={brand.src}
                      alt={brand.label}
                      width={31}
                      height={31}
                      loading="eager"
                      decoding="sync"
                      fetchPriority="high"
                    />
                    <span className="wk-squircle-tip">{brand.label}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Mobile & tablet (<1180px) centered 7-logo arc */}
      <div className="wk-squircle-mobile-arc" aria-label="Integrated coding agents and workspace tools">
        {mobileArcLogos.map((brand) => (
          <div key={brand.id} className="wk-squircle" aria-label={brand.label}>
            <img
              src={brand.src}
              alt={brand.label}
              width={24}
              height={24}
              loading="eager"
              decoding="sync"
              fetchPriority="high"
            />
          </div>
        ))}
      </div>
    </>
  );
};
