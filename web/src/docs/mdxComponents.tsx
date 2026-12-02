import React, { useEffect, useMemo, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import {
  AlertTriangle,
  ArrowUpRight,
  BookOpen,
  CheckCircle2,
  FolderOpen,
  Info,
  ShieldCheck,
  Terminal,
  Wrench,
} from "lucide-react";
import { useMotion } from "../motion/MotionContext";
import { MotionCopyButton, triggerCommandShimmer } from "../components/MotionCopyButton";
import { LAUNCHER_OPTIONS, useDocs } from "./DocsContext";

gsap.registerPlugin(ScrollTrigger);

function extractNodeText(node: React.ReactNode): string {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(extractNodeText).join("");
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return extractNodeText(node.props.children);
  }
  return "";
}

/**
 * Wraps build-time Shiki `<pre>` blocks in a warm roasted-espresso frame with 1-click Copy.
 */
export const DocsPre: React.FC<React.HTMLAttributes<HTMLPreElement>> = ({
  children,
  className = "",
  ...rest
}) => {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const rawText = useMemo(() => extractNodeText(children).replace(/\n$/, ""), [children]);

  return (
    <div ref={wrapRef} className="wkd-code-frame wk-cmd-shimmer-host">
      <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
      <div className="wkd-code-toolbar">
        <span className="wkd-code-dots" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
        <MotionCopyButton
          text={rawText}
          variant="mocha"
          size="sm"
          shimmerTargetRef={wrapRef}
          ariaLabel="Copy code snippet"
        />
      </div>
      <pre className={`wkd-shiki-pre ${className}`} data-shimmer-code {...rest}>
        {children}
      </pre>
    </div>
  );
};

export const DocsTable: React.FC<React.TableHTMLAttributes<HTMLTableElement>> = ({
  children,
  ...rest
}) => (
  <div className="wkd-table-scroll">
    <table className="wkd-table" {...rest}>
      {children}
    </table>
  </div>
);

export const DocsLink: React.FC<React.AnchorHTMLAttributes<HTMLAnchorElement>> = ({
  href = "",
  children,
  onClick,
  ...rest
}) => {
  const { navigateChapter } = useDocs();

  if (href.startsWith("?page=")) {
    const raw = href.slice("?page=".length);
    const [slugPart, hashPart] = raw.split("#");
    return (
      <a
        href={href}
        onClick={(e) => {
          e.preventDefault();
          onClick?.(e);
          navigateChapter(decodeURIComponent(slugPart), hashPart ? decodeURIComponent(hashPart) : undefined);
        }}
        {...rest}
      >
        {children}
      </a>
    );
  }

  if (href.startsWith("#")) {
    return (
      <a href={href} onClick={onClick} {...rest}>
        {children}
      </a>
    );
  }

  const isExternal = /^https?:\/\//i.test(href);
  return (
    <a
      href={href}
      target={isExternal ? "_blank" : undefined}
      rel={isExternal ? "noreferrer" : undefined}
      onClick={onClick}
      {...rest}
    >
      {children}
    </a>
  );
};

export interface NextStepItem {
  slug: string;
  hash?: string;
  title: string;
  description: string;
}

export const NextSteps: React.FC<{ items: NextStepItem[] }> = ({ items }) => {
  const { navigateChapter } = useDocs();
  return (
    <div className="wkd-next-grid" role="navigation" aria-label="Next steps">
      {items.map((item) => (
        <button
          key={`${item.slug}-${item.hash || ""}`}
          type="button"
          className="wkd-next-card"
          onClick={() => navigateChapter(item.slug, item.hash)}
        >
          <div className="wkd-next-card-head">
            <span>{item.title}</span>
            <ArrowUpRight size={15} className="wkd-next-card-arrow" aria-hidden="true" />
          </div>
          <p className="wkd-next-card-desc">{item.description}</p>
        </button>
      ))}
    </div>
  );
};

/**
 * Synced package-runner switcher (`uvx` | `uv tool` | `npx` | `pipx`) usable inside any MDX page.
 */
export const LauncherSelect: React.FC = () => {
  const { launcher, launcherId, setLauncherId } = useDocs();
  const installRef = useRef<HTMLDivElement | null>(null);

  return (
    <div className="wkd-launcher-card">
      <div className="wkd-launcher-row">
        <div>
          <div className="wkd-launcher-eyebrow">Active CLI Launcher</div>
          <div className="wkd-launcher-note">{launcher.note}</div>
        </div>
        <div className="wkd-launcher-pills" role="group" aria-label="Choose CLI launcher">
          {LAUNCHER_OPTIONS.map((opt) => {
            const active = opt.id === launcherId;
            return (
              <button
                key={opt.id}
                type="button"
                className={`wkd-launcher-pill ${active ? "is-active" : ""}`}
                aria-pressed={active}
                onClick={() => setLauncherId(opt.id)}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {launcher.installCmd ? (
        <div ref={installRef} className="wkd-launcher-install wk-cmd-shimmer-host">
          <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
          <span className="wkd-launcher-install-tag">One-time install</span>
          <code data-shimmer-code>$ {launcher.installCmd}</code>
          <MotionCopyButton
            text={launcher.installCmd}
            variant="amber"
            size="sm"
            shimmerTargetRef={installRef}
            ariaLabel="Copy one-time install command"
          />
        </div>
      ) : null}
    </div>
  );
};

export interface TerminalOutLine {
  badge?: string;
  tone?: "ok" | "info" | "warn" | "muted";
  text: string;
}

export interface TerminalBlockProps {
  step?: string;
  title: string;
  why?: string;
  subcommand?: string;
  rawCommand?: string;
  output: TerminalOutLine[];
  artifact?: string;
  meta?: string;
}

/**
 * Scroll-choreographed interactive command + stdout + file-artifact card inside MDX guides.
 */
export const TerminalBlock: React.FC<TerminalBlockProps> = ({
  step,
  title,
  why,
  subcommand,
  rawCommand,
  output,
  artifact,
  meta,
}) => {
  const cardRef = useRef<HTMLDivElement | null>(null);
  const cmdBarRef = useRef<HTMLDivElement | null>(null);
  const { formatCli, repoSlug, launcherId } = useDocs();
  const { reducedMotion, freezeSeconds } = useMotion();
  const staticMotion = reducedMotion || freezeSeconds !== null;

  const resolvedCmd = useMemo(() => {
    const raw = rawCommand
      ? rawCommand.replace(/__REPO__/g, repoSlug)
      : subcommand
      ? formatCli(subcommand.replace(/__REPO__/g, repoSlug))
      : "";
    return raw;
  }, [rawCommand, subcommand, formatCli, repoSlug]);

  // Entrance choreography when scrolled into view
  useEffect(() => {
    const card = cardRef.current;
    if (!card || staticMotion) return;

    const ctx = gsap.context(() => {
      const lines = card.querySelectorAll<HTMLElement>("[data-term-line]");
      const badge = card.querySelector<HTMLElement>("[data-term-artifact]");

      const tl = gsap.timeline({
        scrollTrigger: {
          trigger: card,
          start: "top 90%",
          toggleActions: "play none none none",
        },
      });

      tl.fromTo(
        card,
        { y: 18, autoAlpha: 0 },
        { y: 0, autoAlpha: 1, duration: 0.42, ease: "power3.out" },
        0
      );

      if (lines.length) {
        tl.fromTo(
          lines,
          { y: 5, autoAlpha: 0 },
          { y: 0, autoAlpha: 1, duration: 0.2, stagger: 0.038, ease: "power2.out" },
          0.11
        );
      }

      if (badge) {
        tl.fromTo(
          badge,
          { scale: 0.96, autoAlpha: 0 },
          { scale: 1, autoAlpha: 1, duration: 0.26, ease: "back.out(1.4)" },
          0.24
        );
      }
    }, cardRef);

    return () => ctx.revert();
  }, [staticMotion]);

  // Subtle shimmer when user toggles launcher
  const firstRenderRef = useRef(true);
  useEffect(() => {
    if (firstRenderRef.current) {
      firstRenderRef.current = false;
      return;
    }
    if (!staticMotion && subcommand) {
      triggerCommandShimmer(cmdBarRef.current, reducedMotion);
    }
  }, [launcherId, staticMotion, subcommand, reducedMotion]);

  return (
    <div ref={cardRef} className="wkd-term-card">
      <div className="wkd-term-header">
        {step ? <span className="wkd-term-step">{step}</span> : <Terminal size={16} className="wkd-term-icon" />}
        <div>
          <div className="wkd-term-title">{title}</div>
          {why ? <p className="wkd-term-why">{why}</p> : null}
        </div>
      </div>

      <div ref={cmdBarRef} className="wkd-term-cmd wk-cmd-shimmer-host">
        <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
        <div className="wkd-term-cmd-text">
          <span className="wkd-term-prompt" aria-hidden="true">
            $
          </span>
          <code data-shimmer-code>{resolvedCmd}</code>
        </div>
        <MotionCopyButton
          text={resolvedCmd}
          variant="mocha"
          size="sm"
          shimmerTargetRef={cmdBarRef}
          ariaLabel={`Copy command: ${title}`}
        />
      </div>

      <div className="wkd-term-stdout" role="region" aria-label={`${title} terminal output`}>
        {output.map((ln, idx) => (
          <div key={idx} className="wkd-term-line" data-term-line>
            {ln.badge ? (
              <span className={`wkd-term-badge tone-${ln.tone || "muted"}`}>{ln.badge}</span>
            ) : null}
            <span className="wkd-term-out-text">{ln.text}</span>
          </div>
        ))}
      </div>

      {artifact || meta ? (
        <div className="wkd-term-footer" data-term-artifact>
          {artifact ? (
            <span className="wkd-term-artifact">
              <FolderOpen size={13} aria-hidden="true" />
              <code>{artifact}</code>
            </span>
          ) : <span />}
          {meta ? <span className="wkd-term-meta">{meta}</span> : null}
        </div>
      ) : null}
    </div>
  );
};

type EditorId = "claude" | "cursor" | "vscode" | "antigravity";

const EDITORS: {
  id: EditorId;
  label: string;
  logo: string;
  path: string;
  topKey: "mcpServers" | "servers";
}[] = [
  {
    id: "claude",
    label: "Claude Desktop",
    logo: "./logos/claude.svg",
    path: "~/Library/Application Support/Claude/claude_desktop_config.json",
    topKey: "mcpServers",
  },
  {
    id: "cursor",
    label: "Cursor",
    logo: "./logos/cursor.svg",
    path: ".cursor/mcp.json",
    topKey: "mcpServers",
  },
  {
    id: "vscode",
    label: "VS Code",
    logo: "./logos/vscode.svg",
    path: ".vscode/mcp.json",
    topKey: "servers",
  },
  {
    id: "antigravity",
    label: "Antigravity",
    logo: "./logos/gemini.svg",
    path: "~/.gemini/antigravity/mcp_config.json",
    topKey: "mcpServers",
  },
];

export const McpConfigTabs: React.FC = () => {
  const [editorId, setEditorId] = useState<EditorId>("claude");
  const { launcher } = useDocs();
  const boxRef = useRef<HTMLDivElement | null>(null);

  const active = EDITORS.find((e) => e.id === editorId) || EDITORS[0];
  const jsonText = useMemo(() => {
    const serverSpec: Record<string, unknown> =
      active.topKey === "servers"
        ? {
            type: "stdio",
            command: launcher.mcpCommand,
            ...(launcher.mcpArgs.length ? { args: launcher.mcpArgs } : {}),
          }
        : {
            command: launcher.mcpCommand,
            ...(launcher.mcpArgs.length ? { args: launcher.mcpArgs } : {}),
          };
    return JSON.stringify({ [active.topKey]: { warmknock: serverSpec } }, null, 2);
  }, [active, launcher]);

  return (
    <div className="wkd-mcp-widget">
      <div className="wkd-mcp-tabs" role="tablist" aria-label="Select editor MCP config">
        {EDITORS.map((ed) => {
          const selected = ed.id === editorId;
          return (
            <button
              key={ed.id}
              type="button"
              role="tab"
              aria-selected={selected}
              className={`wkd-mcp-tab ${selected ? "is-active" : ""}`}
              onClick={() => setEditorId(ed.id)}
            >
              <img src={ed.logo} alt="" width={15} height={15} aria-hidden="true" />
              <span>{ed.label}</span>
            </button>
          );
        })}
      </div>

      <div ref={boxRef} className="wkd-mcp-codebox wk-cmd-shimmer-host">
        <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
        <div className="wkd-mcp-codehead">
          <code>{active.path}</code>
          <MotionCopyButton
            text={jsonText}
            variant="mocha"
            size="sm"
            shimmerTargetRef={boxRef}
            ariaLabel={`Copy ${active.label} JSON config`}
          />
        </div>
        <pre data-shimmer-code>
          <code>{jsonText}</code>
        </pre>
      </div>
    </div>
  );
};

export const Callout: React.FC<{
  variant?: "info" | "tip" | "warn";
  title: string;
  children: React.ReactNode;
}> = ({ variant = "info", title, children }) => {
  const Icon =
    variant === "warn" ? AlertTriangle : variant === "tip" ? CheckCircle2 : Info;
  return (
    <aside className={`wkd-callout is-${variant}`} aria-label={title}>
      <div className="wkd-callout-head">
        <Icon size={16} aria-hidden="true" />
        <span>{title}</span>
      </div>
      <div className="wkd-callout-body">{children}</div>
    </aside>
  );
};

export const RoleCards: React.FC = () => {
  const { navigateChapter } = useDocs();
  const cards = [
    {
      slug: "quickstart",
      badge: "5-min tutorial",
      title: "Students & Software Engineers",
      desc: "Turn your PDF resume and GitHub history into a verified profile, a 1-page Typst brief, and a 75-word Gmail draft.",
      icon: BookOpen,
    },
    {
      slug: "mcp-server",
      badge: "warmknock-mcp",
      title: "Coding Agent Users",
      desc: "Connect WarmKnock to Claude Code, Cursor, VS Code, or Antigravity over stdio with zero external LLM API keys.",
      icon: Terminal,
    },
    {
      slug: "playbooks",
      hash: "propose-a-fixed-scope-technical-audit",
      badge: "freelance-audit",
      title: "Independent Consultants",
      desc: "Scope fixed-deliverable technical audits backed by unclaimed repository issues, then prep for founder calls.",
      icon: Wrench,
    },
    {
      slug: "playbooks",
      hash: "share-context-on-an-upstream-pull-request",
      badge: "oss-first-pr",
      title: "Open-Source Contributors",
      desc: "Send concise reproduction and design context linked to an existing, human-tested GitHub pull request.",
      icon: ShieldCheck,
    },
  ];

  return (
    <div className="wkd-role-grid">
      {cards.map((c) => {
        const Icon = c.icon;
        return (
          <button
            key={c.badge}
            type="button"
            className="wkd-role-card"
            onClick={() => navigateChapter(c.slug, c.hash)}
          >
            <div className="wkd-role-top">
              <span className="wkd-role-badge">{c.badge}</span>
              <ArrowUpRight size={16} className="wkd-role-arrow" aria-hidden="true" />
            </div>
            <div className="wkd-role-title-row">
              <Icon size={17} className="wkd-role-icon" aria-hidden="true" />
              <span>{c.title}</span>
            </div>
            <p className="wkd-role-desc">{c.desc}</p>
          </button>
        );
      })}
    </div>
  );
};

export const MDX_COMPONENTS = {
  pre: DocsPre,
  table: DocsTable,
  a: DocsLink,
  LauncherSelect,
  TerminalBlock,
  McpConfigTabs,
  Callout,
  RoleCards,
  NextSteps,
};
