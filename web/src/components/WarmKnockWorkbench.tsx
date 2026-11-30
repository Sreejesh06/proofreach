import React, { useEffect, useMemo, useRef, useState } from "react";
import { buildGmailComposeUrl } from "../lib/studioApi";
import { lintColdEmailDraft } from "../lib/draftLinter";
import { MotionCopyButton } from "./MotionCopyButton";

export type WorkbenchTab = "lint" | "setup";

type SamplePresetId = "spray" | "proof" | "custom";
type AgentSetupId =
  | "claude"
  | "cursor"
  | "gemini"
  | "windsurf"
  | "codex"
  | "vscode"
  | "antigravity"
  | "cli";

interface SamplePreset {
  id: Exclude<SamplePresetId, "custom">;
  label: string;
  to: string;
  subject: string;
  body: string;
}

const SAMPLE_PRESETS: Record<Exclude<SamplePresetId, "custom">, SamplePreset> = {
  spray: {
    id: "spray",
    label: "Sample spray-and-pray draft",
    to: "founders@turso.tech",
    subject: "Quick question \u2014 thrilled to supercharge your cutting-edge database",
    body: [
      "Hi team,",
      "",
      "I hope this email finds you well! I love what you're building at Turso \u2014 it's not just a database, it's a game-changer for edge apps.",
      "",
      "I am passionate about distributed systems and would love to pick your brain over a quick coffee chat whenever you're free.",
      "",
      "Best,",
      "Alex",
    ].join("\n"),
  },
  proof: {
    id: "proof",
    label: "Sample proof-backed draft",
    to: "glauber@turso.tech",
    subject: "Turso WAL frame batching on high-RTT links",
    body: [
      "Hi Glauber,",
      "",
      "Benchmarked libSQL embedded replica sync (#819) from Bengaluru to us-east today and noticed frame acknowledgements serialize every 64 pages over 120ms RTT links. Built a small Rust WAL shipping prototype that pipelines 4 batches in flight and cuts cold sync time from 1.9s to 610ms.",
      "",
      "Put together a 1-page Typst note with the flamegraph and benchmark script for a systems intern role. Open to a 15-min call next week?",
      "",
      "Alex",
    ].join("\n"),
  },
};

interface AgentSetupSpec {
  id: AgentSetupId;
  label: string;
  logo?: string;
  fileBadge: string;
  code: string;
  note: string;
}

interface WarmKnockWorkbenchProps {
  open: boolean;
  initialTab?: WorkbenchTab;
  onClose: () => void;
  repoSlug: string;
}

export const WarmKnockWorkbench: React.FC<WarmKnockWorkbenchProps> = ({
  open,
  initialTab = "lint",
  onClose,
  repoSlug,
}) => {
  const [activeTab, setActiveTab] = useState<WorkbenchTab>(initialTab);
  const [preset, setPreset] = useState<SamplePresetId>("spray");
  const [toEmail, setToEmail] = useState<string>(SAMPLE_PRESETS.spray.to);
  const [subject, setSubject] = useState<string>(SAMPLE_PRESETS.spray.subject);
  const [body, setBody] = useState<string>(SAMPLE_PRESETS.spray.body);
  const [agentId, setAgentId] = useState<AgentSetupId>("claude");

  const draftSurfaceRef = useRef<HTMLDivElement | null>(null);
  const setupCodeRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (open) {
      setActiveTab(initialTab);
    }
  }, [open, initialTab]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  const cleanSlug = repoSlug.trim() || "warmknock/warmknock";

  const setupSpecs = useMemo<AgentSetupSpec[]>(
    () => [
      {
        id: "claude",
        label: "Claude Code",
        logo: "./logos/claude.svg",
        fileBadge: "Terminal · Skill + 7-Tool MCP",
        code: [
          `npx skills add ${cleanSlug}`,
          "claude mcp add warmknock -- uvx --from warmknock warmknock-mcp",
        ].join("\n"),
        note: "Runs inside your active Claude Code session with $0 in extra model API keys.",
      },
      {
        id: "cursor",
        label: "Cursor",
        logo: "./logos/cursor.svg",
        fileBadge: ".cursor/mcp.json",
        code: JSON.stringify(
          {
            mcpServers: {
              warmknock: {
                command: "uvx",
                args: ["--from", "warmknock", "warmknock-mcp"],
              },
            },
          },
          null,
          2
        ),
        note: "Exposes research_target, lint_draft, compile_brief_pdf, and stage_gmail_draft to Cursor Composer.",
      },
      {
        id: "gemini",
        label: "Gemini CLI",
        logo: "./logos/gemini.svg",
        fileBadge: "~/.gemini/settings.json",
        code: [
          `npx skills add ${cleanSlug}`,
          "gemini mcp add warmknock uvx -- --from warmknock warmknock-mcp",
        ].join("\n"),
        note: "Works directly inside Gemini CLI using your existing Google login with $0 extra keys.",
      },
      {
        id: "windsurf",
        label: "Windsurf",
        logo: "./logos/windsurf.svg",
        fileBadge: "~/.codeium/windsurf/mcp_config.json",
        code: JSON.stringify(
          {
            mcpServers: {
              warmknock: {
                command: "uvx",
                args: ["--from", "warmknock", "warmknock-mcp"],
              },
            },
          },
          null,
          2
        ),
        note: "Connects Cascade in Windsurf to local GitHub triage, Typst PDF compilation, and Gmail Drafts.",
      },
      {
        id: "codex",
        label: "Codex",
        logo: "./logos/openai.svg",
        fileBadge: "Terminal · Codex CLI",
        code: [
          `npx skills add ${cleanSlug}`,
          "codex mcp add warmknock -- uvx --from warmknock warmknock-mcp",
        ].join("\n"),
        note: "Connects WarmKnock over local stdio with SSRF-guarded fetches and SQLite WAL deduplication.",
      },
      {
        id: "vscode",
        label: "VS Code & Copilot",
        logo: "./logos/vscode.svg",
        fileBadge: ".vscode/mcp.json",
        code: JSON.stringify(
          {
            servers: {
              warmknock: {
                type: "stdio",
                command: "uvx",
                args: ["--from", "warmknock", "warmknock-mcp"],
              },
            },
          },
          null,
          2
        ),
        note: "Works in VS Code Agent Mode with GitHub Copilot, Cline, and Roo Code.",
      },
      {
        id: "antigravity",
        label: "Antigravity",
        logo: "./logos/gemini.svg",
        fileBadge: "~/.gemini/config/mcp_config.json",
        code: JSON.stringify(
          {
            mcpServers: {
              warmknock: {
                command: "uvx",
                args: ["--from", "warmknock", "warmknock-mcp"],
              },
            },
          },
          null,
          2
        ),
        note: `Pair with npx skills add ${cleanSlug} so your agent loads the outreach playbook automatically.`,
      },
      {
        id: "cli",
        label: "Terminal CLI",
        fileBadge: "Shell · Python 3.11+",
        code: [
          "uv tool install warmknock",
          "warmknock init --resume cv.pdf --github your-handle",
          "warmknock brief turso.tech --mode internship",
        ].join("\n"),
        note: "Compiles a 1-page offline Typst PDF in ~80ms and stages a plain-text Gmail draft.",
      },
    ],
    [cleanSlug]
  );

  const lint = useMemo(() => lintColdEmailDraft(subject, body), [subject, body]);

  const composeUrl = useMemo(
    () => buildGmailComposeUrl(toEmail, subject, body),
    [toEmail, subject, body]
  );

  const fullCopyPayload = useMemo(
    () => (subject.trim() ? `Subject: ${subject.trim()}\n\n${body}` : body),
    [subject, body]
  );

  const applyPreset = (id: Exclude<SamplePresetId, "custom">) => {
    const spec = SAMPLE_PRESETS[id];
    setPreset(id);
    setToEmail(spec.to);
    setSubject(spec.subject);
    setBody(spec.body);
  };

  const handleClearCustom = () => {
    setPreset("custom");
    setToEmail("");
    setSubject("");
    setBody("");
    window.requestAnimationFrame(() => textareaRef.current?.focus());
  };

  if (!open) return null;

  const currentAgent = setupSpecs.find((s) => s.id === agentId) || setupSpecs[0];

  const wordStatusText =
    lint.wordBudgetState === "empty"
      ? "Paste a founder draft"
      : lint.wordBudgetState === "optimal"
      ? "Optimal 45\u201390w range"
      : lint.wordBudgetState === "short"
      ? "Under 45w target"
      : "Over 90w cap";

  return (
    <div
      className="wk-workbench-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="WarmKnock Draft Check and Agent Setup Workbench"
      data-workbench-dialog
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="wk-workbench-dialog" data-lenis-prevent>
        {/* Top Modal Header + Mode Tabs */}
        <div className="wk-workbench-header">
          <div className="wk-workbench-tabs" role="tablist" aria-label="Workbench tools">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "lint"}
              className={`wk-workbench-tab ${activeTab === "lint" ? "is-active" : ""}`}
              onClick={() => setActiveTab("lint")}
            >
              <span className="wk-workbench-tab-dot" aria-hidden="true" />
              <span>Live Draft Check</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "setup"}
              className={`wk-workbench-tab ${activeTab === "setup" ? "is-active" : ""}`}
              onClick={() => setActiveTab("setup")}
            >
              <span>Agent &amp; CLI Setup</span>
            </button>
          </div>

          <div className="wk-workbench-header-right">
            <span className="wk-workbench-speed-pill">
              {lint.scanMs.toFixed(1)}ms · O(N) local
            </span>
            <button
              type="button"
              className="wk-workbench-close"
              onClick={onClose}
              aria-label="Close workbench"
            >
              <span>ESC</span>
            </button>
          </div>
        </div>

        {activeTab === "lint" ? (
          <div className="wk-workbench-body">
            {/* Sample Preset Toggle Row */}
            <div className="wk-workbench-preset-bar">
              <div className="wk-workbench-presets" role="group" aria-label="Sample email presets">
                <button
                  type="button"
                  className={`wk-preset-chip ${preset === "spray" ? "is-active" : ""}`}
                  onClick={() => applyPreset("spray")}
                >
                  Sample spray-and-pray draft
                </button>
                <button
                  type="button"
                  className={`wk-preset-chip ${preset === "proof" ? "is-active" : ""}`}
                  onClick={() => applyPreset("proof")}
                >
                  Sample proof-backed draft
                </button>
                <button
                  type="button"
                  className={`wk-preset-chip ${preset === "custom" ? "is-active" : ""}`}
                  onClick={handleClearCustom}
                >
                  Paste your own
                </button>
              </div>

              <div className="wk-workbench-meter-summary">
                <span className="wk-tabular-stat">
                  <strong>{lint.wordCount}</strong> words · {wordStatusText}
                </span>
                <span
                  className={`wk-lint-verdict-pill ${
                    lint.clean ? "is-clean" : lint.issues.length > 0 ? "is-warn" : ""
                  }`}
                >
                  {lint.wordCount === 0
                    ? "Waiting for text"
                    : lint.clean
                    ? `0 warnings · ${lint.proofAnchors.length} proof anchors`
                    : `${lint.issues.length} ${lint.issues.length === 1 ? "issue" : "issues"} flagged`}
                </span>
              </div>
            </div>

            {/* Animated Word-Budget & Proof Meter Bar */}
            <div className="wk-workbench-meter-rail" aria-hidden="true">
              <div
                className={`wk-workbench-meter-fill ${lint.clean ? "is-clean" : "is-warn"}`}
                style={{ transform: `scaleX(${(lint.readinessPct / 100).toFixed(3)})` }}
              />
            </div>

            {/* Two-Column Split: Editable Draft Left, Live Diagnostics & Annotated Preview Right */}
            <div className="wk-workbench-grid">
              <div
                ref={draftSurfaceRef}
                className="wk-workbench-editor-card wk-cmd-shimmer-host"
              >
                <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />

                <div className="wk-workbench-field-row">
                  <label htmlFor="wk-wb-to">To</label>
                  <input
                    id="wk-wb-to"
                    type="email"
                    value={toEmail}
                    onChange={(e) => {
                      setPreset("custom");
                      setToEmail(e.target.value);
                    }}
                    placeholder="founder@startup.dev"
                  />
                </div>

                <div className="wk-workbench-field-row">
                  <label htmlFor="wk-wb-subject">Subject</label>
                  <input
                    id="wk-wb-subject"
                    type="text"
                    value={subject}
                    onChange={(e) => {
                      setPreset("custom");
                      setSubject(e.target.value);
                    }}
                    placeholder="Specific repo bottleneck or benchmark note"
                  />
                </div>

                <textarea
                  ref={textareaRef}
                  data-shimmer-code
                  className="wk-workbench-textarea"
                  aria-label="Founder cold email body"
                  value={body}
                  onChange={(e) => {
                    setPreset("custom");
                    setBody(e.target.value);
                  }}
                  placeholder="Write or paste a short founder email (45 to 90 words) citing an #issue, PR, or benchmark..."
                  rows={8}
                />
              </div>

              <div className="wk-workbench-diagnostics">
                {/* Inline Highlighted Preview */}
                <div className="wk-workbench-preview-box">
                  <div className="wk-workbench-subhead">
                    <span>Inline Signal &amp; Filler Map</span>
                    <span>
                      {lint.proofAnchors.length > 0
                        ? `${lint.proofAnchors.length} proof ${
                            lint.proofAnchors.length === 1 ? "anchor" : "anchors"
                          }`
                        : "0 proof anchors"}
                    </span>
                  </div>

                  {lint.segments.length === 0 ? (
                    <p className="wk-workbench-empty-hint">
                      Type or paste your email on the left to highlight filler phrases and concrete
                      engineering proof in real time.
                    </p>
                  ) : (
                    <div className="wk-workbench-highlighted-prose">
                      {lint.segments.map((seg, i) =>
                        seg.kind === "flagged" ? (
                          <mark key={i} className="wk-hl-flagged">
                            {seg.text}
                          </mark>
                        ) : seg.kind === "proof" ? (
                          <mark key={i} className="wk-hl-proof">
                            {seg.text}
                          </mark>
                        ) : (
                          <React.Fragment key={i}>{seg.text}</React.Fragment>
                        )
                      )}
                    </div>
                  )}
                </div>

                {/* Issue Cards or Clean Proof Summary */}
                <div className="wk-workbench-issues-list">
                  {lint.wordCount === 0 ? null : lint.clean ? (
                    <div className="wk-workbench-clean-card">
                      <div className="wk-workbench-clean-title">
                        Ready for human review · 0 filler patterns detected
                      </div>
                      <p className="wk-workbench-clean-desc">
                        Stays inside the {lint.wordCount}-word founder read budget and cites
                        concrete engineering proof ({lint.proofAnchors.slice(0, 4).join(", ")}).
                      </p>
                    </div>
                  ) : (
                    lint.issues.map((issue) => (
                      <div key={issue.id} className="wk-workbench-issue-card">
                        <div className="wk-workbench-issue-top">
                          <span className="wk-issue-badge">{issue.label}</span>
                          <code className="wk-issue-match">{issue.matched}</code>
                        </div>
                        <p className="wk-issue-fix">{issue.fix}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>

            {/* Bottom Utility Bar: Motion Copy + 1-Click Gmail Compose */}
            <div className="wk-workbench-footer">
              <span className="wk-workbench-guardrail-note">
                Runs 100% in your browser · Draft-only Gmail compose (never auto-sends)
              </span>

              <div className="wk-workbench-footer-actions">
                <MotionCopyButton
                  text={fullCopyPayload}
                  label="Copy draft"
                  copiedLabel="Copied"
                  variant="amber"
                  shimmerTargetRef={draftSurfaceRef}
                />

                <a
                  href={composeUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="wk-workbench-gmail-btn"
                >
                  <img src="./logos/gmail.svg" alt="" width={15} height={15} />
                  <span>Open in Gmail Compose</span>
                  <span aria-hidden="true">↗</span>
                </a>
              </div>
            </div>
          </div>
        ) : (
          <div className="wk-workbench-body">
            <div className="wk-workbench-setup-intro">
              <div className="wk-workbench-agent-pills" role="group" aria-label="Choose coding agent or CLI">
                {setupSpecs.map((spec) => (
                  <button
                    key={spec.id}
                    type="button"
                    className={`wk-preset-chip ${agentId === spec.id ? "is-active" : ""}`}
                    onClick={() => setAgentId(spec.id)}
                  >
                    {spec.logo ? (
                      <img
                        src={spec.logo}
                        alt=""
                        width={14}
                        height={14}
                        style={{ objectFit: "contain", flexShrink: 0 }}
                      />
                    ) : null}
                    <span>{spec.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div
              ref={setupCodeRef}
              className="wk-workbench-code-block wk-cmd-shimmer-host"
            >
              <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />

              <div className="wk-workbench-code-topbar">
                <span className="wk-workbench-file-badge">{currentAgent.fileBadge}</span>
                <MotionCopyButton
                  text={currentAgent.code}
                  label="Copy"
                  copiedLabel="Copied"
                  variant="mocha"
                  size="sm"
                  shimmerTargetRef={setupCodeRef}
                />
              </div>

              <pre className="wk-workbench-pre" data-shimmer-code>
                <code>{currentAgent.code}</code>
              </pre>
            </div>

            <div className="wk-workbench-setup-meta">
              <p className="wk-workbench-setup-note">{currentAgent.note}</p>
              <div className="wk-workbench-setup-facts">
                <span>7 stdio MCP tools</span>
                <span>·</span>
                <span>~80ms local Typst PDF</span>
                <span>·</span>
                <span>SQLite WAL state</span>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
