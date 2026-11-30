import React from "react";
import { useMotion } from "../motion/MotionContext";
import { GitHubRepoActions } from "./GitHubRepoActions";

interface NavbarProps {
  onOpenWorkbench: () => void;
  repoSlug: string;
}

const SECTION_LINKS: { id: string; label: string; href: string }[] = [
  { id: "why", label: "Why", href: "#why" },
  { id: "showcase", label: "Showcase", href: "#showcase" },
  { id: "architecture", label: "Architecture", href: "#architecture" },
  { id: "anatomy", label: "Anatomy", href: "#anatomy" },
  { id: "faq", label: "FAQ", href: "#faq" },
];

export const Navbar: React.FC<NavbarProps> = ({ onOpenWorkbench, repoSlug }) => {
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
          <button
            type="button"
            className="wk-cmdk-btn"
            onClick={onOpenWorkbench}
            aria-label="Open Draft Check and CLI setup workbench"
          >
            <svg
              className="wk-cmdk-icon"
              viewBox="0 0 16 16"
              width={14}
              height={14}
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M7.4 1.6L8.65 4.65L11.7 5.9L8.65 7.15L7.4 10.2L6.15 7.15L3.1 5.9L6.15 4.65L7.4 1.6Z"
                stroke="currentColor"
                strokeWidth="1.35"
                strokeLinejoin="round"
              />
              <path
                d="M10.4 11.9L11.8 13.3L14.5 10.4"
                stroke="currentColor"
                strokeWidth="1.45"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className="wk-cmdk-label">Draft Check</span>
            <kbd className="wk-kbd">⌘K</kbd>
          </button>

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
