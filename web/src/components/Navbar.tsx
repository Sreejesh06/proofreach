import React from "react";
import { BookOpen } from "lucide-react";
import { GitHubRepoActions } from "./GitHubRepoActions";

interface NavbarProps {
  repoSlug: string;
  activeView: "home" | "docs";
  onNavigateHome: (sectionHref?: string) => void;
  onNavigateDocs: () => void;
}

const SECTION_LINKS: { id: string; label: string; href: string }[] = [
  { id: "why", label: "Why", href: "#why" },
  { id: "showcase", label: "Showcase", href: "#showcase" },
  { id: "architecture", label: "Architecture", href: "#architecture" },
  { id: "anatomy", label: "Anatomy", href: "#anatomy" },
  { id: "faq", label: "FAQ", href: "#faq" },
];

export const Navbar: React.FC<NavbarProps> = ({
  repoSlug,
  activeView,
  onNavigateHome,
  onNavigateDocs,
}) => {
  const isDocs = activeView === "docs";

  return (
    <header className="wk-nav-wrap">
      <div className="wk-nav-glass" aria-hidden="true" />
      <div className="wk-nav-inner">
        <div className="wk-nav-brand-group">
          <button
            type="button"
            className="wk-brand"
            onClick={() => onNavigateHome()}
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
          <span className="wk-version-pill">v0.5.0 · MIT</span>
        </div>

        <nav className="wk-nav-links" aria-label="Page sections">
          {SECTION_LINKS.map((item) => (
            <button
              key={item.id}
              type="button"
              className="wk-nav-link"
              onClick={() => onNavigateHome(item.href)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="wk-nav-actions">
          <button
            type="button"
            className={`wk-docs-btn ${isDocs ? "is-active" : ""}`}
            aria-current={isDocs ? "page" : undefined}
            onClick={() => onNavigateDocs()}
          >
            <BookOpen size={14} aria-hidden="true" />
            <span>Docs</span>
          </button>

          <GitHubRepoActions repoSlug={repoSlug} variant="navbar" />
        </div>
      </div>
    </header>
  );
};
