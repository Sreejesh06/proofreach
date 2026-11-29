import React, { useEffect, useMemo, useRef, useState } from "react";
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
  onSelectTargetDomain: (domain: string) => void;
  repoSlug: string;
}

export const SpotlightPalette: React.FC<SpotlightPaletteProps> = ({
  open,
  onClose,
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
        id: "sec-why",
        title: "Why cold outreach gets ignored",
        subtitle: "Jump to sticky split-screen contrast between ATS piles and working proof",
        badge: "Section",
        run: () => {
          onClose();
          setTimeout(() => scrollToTarget("#why"), 40);
        },
      },
      {
        id: "sec-showcase",
        title: "Inspect 1-page Typst briefs and playbooks",
        subtitle: "Jump to horizontal showcase of Linear Minimal, Stripe RFC, Academic, and Matrix briefs",
        badge: "Section",
        run: () => {
          onClose();
          setTimeout(() => scrollToTarget("#showcase"), 40);
        },
      },
      {
        id: "sec-architecture",
        title: "Explore local-first architecture",
        subtitle: "Jump to 6 frosted architecture cards: SKILL.md, SSRF guard, 0-PR scan, Typst, O(N) check",
        badge: "Section",
        run: () => {
          onClose();
          setTimeout(() => scrollToTarget("#architecture"), 40);
        },
      },
      {
        id: "sec-anatomy",
        title: "Watch 76-word founder email transformation",
        subtitle: "Jump to self-playing cold-email critique and proof callout reel",
        badge: "Section",
        run: () => {
          onClose();
          setTimeout(() => scrollToTarget("#anatomy"), 40);
        },
      },
      {
        id: "sec-faq",
        title: "Read guardrails and privacy FAQ",
        subtitle: "Draft-only lock, zero extra API keys, offline Typst fonts, and maintainer respect",
        badge: "Section",
        run: () => {
          onClose();
          setTimeout(() => scrollToTarget("#faq"), 40);
        },
      },
      {
        id: "target-turso",
        title: "Load Turso benchmark brief (turso.tech)",
        subtitle: "libsql#819 · WAL frame batching over 120ms RTT",
        badge: "Target",
        run: () => {
          onSelectTargetDomain("turso.tech");
          onClose();
          setTimeout(() => scrollToTarget("#showcase"), 40);
        },
      },
      {
        id: "target-linear",
        title: "Load Linear client-sync brief (linear.app)",
        subtitle: "linear-sdk#312 · IndexedDB delta compaction pass",
        badge: "Target",
        run: () => {
          onSelectTargetDomain("linear.app");
          onClose();
          setTimeout(() => scrollToTarget("#showcase"), 40);
        },
      },
      {
        id: "target-posthog",
        title: "Load PostHog ingestion brief (posthog.com)",
        subtitle: "posthog#24108 · rrweb session-replay buffer watermark",
        badge: "Target",
        run: () => {
          onSelectTargetDomain("posthog.com");
          onClose();
          setTimeout(() => scrollToTarget("#showcase"), 40);
        },
      },
      {
        id: "target-raycast",
        title: "Load Raycast extension-host brief (raycast.com)",
        subtitle: "extensions#14902 · read-only V8 bytecode warm cache",
        badge: "Target",
        run: () => {
          onSelectTargetDomain("raycast.com");
          onClose();
          setTimeout(() => scrollToTarget("#showcase"), 40);
        },
      },
      {
        id: "copy-skill",
        title: `Copy agent skill command: npx skills add ${repoSlug}`,
        subtitle: "Works inside Claude Code, Cursor, Codex, and Gemini CLI with $0 extra keys",
        badge: "Copy",
        run: () => {
          navigator.clipboard?.writeText(`npx skills add ${repoSlug}`).catch(() => {});
          setCopiedId("copy-skill");
          setTimeout(() => {
            setCopiedId(null);
            onClose();
          }, 520);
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
          }, 520);
        },
      },
      {
        id: "copy-mcp",
        title: "Copy MCP server: uvx --from warmknock warmknock-mcp",
        subtitle: "7-tool stdio MCP server for local research, PDF briefs, and Gmail drafts",
        badge: "Copy",
        run: () => {
          navigator.clipboard?.writeText("uvx --from warmknock warmknock-mcp").catch(() => {});
          setCopiedId("copy-mcp");
          setTimeout(() => {
            setCopiedId(null);
            onClose();
          }, 520);
        },
      },
    ],
    [onClose, onSelectTargetDomain, repoSlug, scrollToTarget]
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
            placeholder="Jump to sections, startup briefs, or install commands..."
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
                    {copiedId === item.id ? "✓ Copied to clipboard" : item.title}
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
