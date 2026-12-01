import React from "react";
import { useMotion } from "../motion/MotionContext";
import { GitHubRepoActions } from "./GitHubRepoActions";

interface NavbarProps {
  repoSlug: string;
}

const SECTION_LINKS: { id: string; label: string; href: string }[] = [
  { id: "why", label: "Why", href: "#why" },
  { id: "showcase", label: "Showcase", href: "#showcase" },
  { id: "architecture", label: "Architecture", href: "#architecture" },
  { id: "anatomy", label: "Anatomy", href: "#anatomy" },
  { id: "faq", label: "FAQ", href: "#faq" },
];

export const Navbar: React.FC<NavbarProps> = ({ repoSlug }) => {
  const { scrollToTarget } = useMotion();

  return (
    <header className="wk-nav-wrap">
      <div className="wk-nav-glass" aria-hidden="true" />
      <div className="wk-nav-inner">
        <div className="wk-nav-brand-group">
          <button
            type="button"
            className="wk-brand"
            onClick={() => scrollToTarget("#top")}
            aria-label="WarmKnock home"
          >
            <picture>
              <source srcSet="./mascot/warmknock-mark.webp" type="image/webp" />
              <img
                src="./mascot/warmknock-mark.png"
                alt="WarmKnock emblem"
                width={32}
                height={32}
                loading="eager"
                decoding="sync"
                className="wk-brand-mark"
              />
            </picture>
            <span className="wk-brand-name">WarmKnock</span>
          </button>
          <span className="wk-version-pill">v0.4.0 · MIT</span>
        </div>

        <nav className="wk-nav-links" aria-label="Page sections">
          {SECTION_LINKS.map((item) => (
            <button
              key={item.id}
              type="button"
              className="wk-nav-link"
              onClick={() => scrollToTarget(item.href)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="wk-nav-actions">
          <a
            href={`https://github.com/${repoSlug}#readme`}
            target="_blank"
            rel="noreferrer"
            className="wk-docs-link"
          >
            Docs
          </a>

          <GitHubRepoActions repoSlug={repoSlug} variant="navbar" />
        </div>
      </div>
    </header>
  );
};
