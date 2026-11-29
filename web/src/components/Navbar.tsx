import React from "react";
import { StudioView } from "../lib/studioApi";
import { Magnetic } from "../motion/primitives";

interface NavbarProps {
  activeView: StudioView;
  onSelectView: (view: StudioView) => void;
  onOpenPalette: () => void;
  repoSlug: string;
  draftsToday: number;
  maxDaily: number;
}

const VIEW_TABS: { id: StudioView; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "triage", label: "Triage" },
  { id: "pipeline", label: "Pipeline" },
  { id: "lint", label: "Draft lint" },
];

export const Navbar: React.FC<NavbarProps> = ({
  activeView,
  onSelectView,
  onOpenPalette,
  repoSlug,
  draftsToday,
  maxDaily,
}) => {
  return (
    <header className="wk-nav-wrap">
      <div className="wk-nav-glass" aria-hidden="true" />
      <div className="wk-nav-inner">
        <div style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
          <button
            type="button"
            className="wk-brand"
            onClick={() => onSelectView("overview")}
            aria-label="WarmKnock home"
          >
            <picture>
              <source srcSet="./mascot/warmknock-mark.webp" type="image/webp" />
              <img
                src="./mascot/warmknock-mark.png"
                alt="WarmKnock emblem"
                width={34}
                height={34}
                loading="eager"
                decoding="sync"
                className="wk-brand-mark"
              />
            </picture>
            <span className="wk-brand-name">WarmKnock</span>
          </button>
          <span className="wk-version-pill">v0.4.0 · MIT</span>
          <span
            className="wk-guardrail-pill"
            title={`Draft-only guardrail active (${draftsToday}/${maxDaily} daily cap)`}
          >
            <span
              style={{
                width: 6,
                height: 6,
                borderRadius: 999,
                background: "var(--wk-amber)",
                display: "inline-block",
              }}
            />
            Draft-Only Guardrail
          </span>
        </div>

        <nav className="wk-nav-tabs" aria-label="Workspace views">
          {VIEW_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`wk-nav-tab ${activeView === tab.id ? "is-active" : ""}`}
              aria-current={activeView === tab.id ? "page" : undefined}
              onClick={() => onSelectView(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        <div className="wk-nav-actions">
          <button
            type="button"
            className="wk-cmdk-btn"
            onClick={onOpenPalette}
            aria-label="Open command palette"
          >
            <span className="wk-cmdk-label">Jump</span>
            <kbd className="wk-kbd">⌘K</kbd>
          </button>

          <Magnetic strength={0.2} cursorLabel="GitHub">
            <a
              href={`https://github.com/${repoSlug}`}
              target="_blank"
              rel="noreferrer"
              className="wk-gh-pill"
            >
              <span>GitHub</span>
              <span aria-hidden="true">↗</span>
            </a>
          </Magnetic>
        </div>
      </div>
    </header>
  );
};
