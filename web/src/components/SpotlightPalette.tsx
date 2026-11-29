import React, { useEffect, useMemo, useRef, useState } from "react";
import { StudioView } from "../lib/studioApi";
import { useMotion } from "../motion/MotionContext";

interface PaletteAction {
  id: string;
  title: string;
  subtitle: string;
  badge: string;
  run: () => void;
}

interface SpotlightPaletteProps {
  open: boolean;
  onClose: () => void;
  onSelectView: (view: StudioView) => void;
  onSelectTargetDomain: (domain: string) => void;
  repoSlug: string;
}

export const SpotlightPalette: React.FC<SpotlightPaletteProps> = ({
  open,
  onClose,
  onSelectView,
  onSelectTargetDomain,
  repoSlug,
}) => {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const { scrollToTarget } = useMotion();

  const actions = useMemo<PaletteAction[]>(
    () => [
      {
        id: "sec-live",
        title: "Watch 3-act live brief showcase",
        subtitle: "Jump to animated signal scan, Typst PDF fan, and command ribbon",
        badge: "Section",
        run: () => {
          onSelectView("overview");
          setTimeout(() => scrollToTarget("#live-brief"), 60);
          onClose();
        },
      },
      {
        id: "view-triage",
        title: "Open Triage Studio",
        subtitle: "Inspect startup queue, edit draft note, and preview 1-page PDF",
        badge: "Studio",
        run: () => {
          onSelectView("triage");
          onClose();
        },
      },
      {
        id: "view-pipeline",
        title: "Open Pipeline Board",
        subtitle: "Move drafted notes across Sent, Replied, Interview, and Offer",
        badge: "Studio",
        run: () => {
          onSelectView("pipeline");
          onClose();
        },
      },
      {
        id: "view-lint",
        title: "Open Draft Prose Linter",
        subtitle: "Scan outreach copy in linear time for cliches and filler phrases",
        badge: "Studio",
        run: () => {
          onSelectView("lint");
          onClose();
        },
      },
      {
        id: "sec-anatomy",
        title: "Inspect 76-word founder email transformation",
        subtitle: "Jump to self-playing cold-email critique and proof callout reel",
        badge: "Section",
        run: () => {
          onSelectView("overview");
          setTimeout(() => scrollToTarget("#anatomy"), 60);
          onClose();
        },
      },
      {
        id: "target-turso",
        title: "Load Turso benchmark brief (turso.tech)",
        subtitle: "libsql#819 · WAL frame batching over 120ms RTT",
        badge: "Target",
        run: () => {
          onSelectTargetDomain("turso.tech");
          onSelectView("overview");
          setTimeout(() => scrollToTarget("#live-brief"), 60);
          onClose();
        },
      },
      {
        id: "target-linear",
        title: "Load Linear client-sync brief (linear.app)",
        subtitle: "linear-sdk#312 · IndexedDB delta compaction pass",
        badge: "Target",
        run: () => {
          onSelectTargetDomain("linear.app");
          onSelectView("overview");
          setTimeout(() => scrollToTarget("#live-brief"), 60);
          onClose();
        },
      },
      {
        id: "copy-skill",
        title: `Copy agent skill command: npx skills add ${repoSlug}`,
        subtitle: "Works inside Claude Code, Cursor, Codex, and Gemini CLI",
        badge: "Copy",
        run: () => {
          navigator.clipboard?.writeText(`npx skills add ${repoSlug}`).catch(() => {});
          setCopiedId("copy-skill");
          setTimeout(() => {
            setCopiedId(null);
            onClose();
          }, 550);
        },
      },
      {
        id: "copy-cli",
        title: "Copy CLI install: uv tool install warmknock",
        subtitle: "Local SQLite WAL store + ~80ms Typst brief compiler",
        badge: "Copy",
        run: () => {
          navigator.clipboard?.writeText("uv tool install warmknock").catch(() => {});
          setCopiedId("copy-cli");
          setTimeout(() => {
            setCopiedId(null);
            onClose();
          }, 550);
        },
      },
    ],
    [onClose, onSelectTargetDomain, onSelectView, repoSlug, scrollToTarget]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return actions;
    return actions.filter(
      (a) =>
        a.title.toLowerCase().includes(q) ||
        a.subtitle.toLowerCase().includes(q) ||
        a.badge.toLowerCase().includes(q)
    );
  }, [actions, query]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query, open]);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    const id = window.requestAnimationFrame(() => inputRef.current?.focus());
    return () => window.cancelAnimationFrame(id);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex((prev) => (filtered.length ? (prev + 1) % filtered.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex((prev) =>
          filtered.length ? (prev - 1 + filtered.length) % filtered.length : 0
        );
      } else if (e.key === "Enter" && filtered[selectedIndex]) {
        e.preventDefault();
        filtered[selectedIndex].run();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [filtered, onClose, open, selectedIndex]);

  if (!open) return null;

  return (
    <div
      className="wk-palette-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="WarmKnock command palette"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="wk-palette-dialog" data-lenis-prevent>
        <div className="wk-palette-search">
          <span
            style={{
              fontFamily: "var(--font-mono)",
              fontSize: 13,
              color: "var(--wk-terracotta)",
              fontWeight: 600,
            }}
          >
            ⌘K
          </span>
          <input
            ref={inputRef}
            type="text"
            className="wk-palette-input"
            placeholder="Jump to studio views, startup briefs, or install commands..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button
            type="button"
            className="wk-kbd"
            onClick={onClose}
            style={{ cursor: "pointer" }}
          >
            ESC
          </button>
        </div>

        <div className="wk-palette-list" role="listbox">
          {filtered.length === 0 ? (
            <div style={{ padding: "18px 14px", fontSize: 13.5, color: "var(--wk-ink-muted)" }}>
              No matching commands found.
            </div>
          ) : (
            filtered.map((item, idx) => (
              <button
                key={item.id}
                type="button"
                role="option"
                aria-selected={idx === selectedIndex}
                className={`wk-palette-item ${idx === selectedIndex ? "is-selected" : ""}`}
                onMouseEnter={() => setSelectedIndex(idx)}
                onClick={item.run}
              >
                <div>
                  <div className="wk-palette-item-title">
                    {copiedId === item.id ? "Copied to clipboard!" : item.title}
                  </div>
                  <div className="wk-palette-item-sub">{item.subtitle}</div>
                </div>
                <span className="wk-kbd">{item.badge}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
