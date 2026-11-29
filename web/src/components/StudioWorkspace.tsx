import React, { useEffect, useMemo, useState } from "react";
import {
  buildGmailComposeUrl,
  CompanyRecord,
  lintDraftText,
  PDF_THEMES,
  PdfThemeId,
  PIPELINE_STAGES,
  saveCompanyDraft,
  StudioView,
  updateCompanyStage,
} from "../lib/studioApi";
import { LintReport, runClientProseLint } from "../lib/clientLint";

interface StudioWorkspaceProps {
  activeView: Exclude<StudioView, "overview">;
  liveStudio: boolean;
  csrfToken: string;
  companies: CompanyRecord[];
  onUpdateCompanies: React.Dispatch<React.SetStateAction<CompanyRecord[]>>;
  onSwitchView: (view: StudioView) => void;
  eduWarning?: string;
}

export const StudioWorkspace: React.FC<StudioWorkspaceProps> = ({
  activeView,
  liveStudio,
  csrfToken,
  companies,
  onUpdateCompanies,
  onSwitchView,
  eduWarning,
}) => {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [saveFeedback, setSaveFeedback] = useState("");
  const [lintInput, setLintInput] = useState(() => companies[0]?.body || "");
  const [lintContext, setLintContext] = useState<"auto" | "short" | "document">("auto");
  const [lintReport, setLintReport] = useState<LintReport>(() =>
    runClientProseLint(companies[0]?.body || "", "auto")
  );

  const selected = companies[selectedIdx] || companies[0];

  useEffect(() => {
    let cancelled = false;
    lintDraftText(csrfToken, lintInput, lintContext).then((rep) => {
      if (!cancelled) setLintReport(rep);
    });
    return () => {
      cancelled = true;
    };
  }, [csrfToken, lintInput, lintContext]);

  const liveTriageLint = useMemo(() => {
    if (!selected) return runClientProseLint("");
    return runClientProseLint(`${selected.subject}\n${selected.body}`, "short");
  }, [selected]);

  const patchSelected = (patch: Partial<CompanyRecord>) => {
    if (!selected) return;
    setSaveFeedback("");
    onUpdateCompanies((prev) =>
      prev.map((item, idx) => {
        if (idx !== selectedIdx) return item;
        const next = { ...item, ...patch };
        next.word_count = next.body.trim() ? next.body.trim().split(/\s+/).length : 0;
        next.compose_url = buildGmailComposeUrl(next.to_email, next.subject, next.body);
        return next;
      })
    );
  };

  const handleSaveDraft = async () => {
    if (!selected) return;
    const res = await saveCompanyDraft(csrfToken, {
      domain: selected.domain,
      to_email: selected.to_email,
      subject: selected.subject,
      body: selected.body,
      note: selected.note,
      theme: selected.theme,
    });
    patchSelected({ compose_url: res.compose_url });
    setSaveFeedback(
      res.savedRemote ? "Saved to local SQLite WAL" : "Updated in studio session"
    );
  };

  const handleMoveStage = async (domain: string, nextStage: string) => {
    onUpdateCompanies((prev) =>
      prev.map((c) => (c.domain === domain ? { ...c, stage: nextStage } : c))
    );
    await updateCompanyStage(csrfToken, domain, nextStage);
  };

  return (
    <main className="wk-studio-wrap">
      <div className="wk-container">
        <div className="wk-studio-banner">
          <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <span className="wk-mascot-glow">
              <picture>
                <source srcSet="./mascot/mascot-stamp.webp" type="image/webp" />
                <img
                  src="./mascot/mascot-stamp.png"
                  alt="Ember WarmKnock mascot"
                  width={38}
                  height={38}
                  loading="eager"
                  decoding="sync"
                  style={{ position: "relative", zIndex: 1 }}
                />
              </picture>
            </span>
            <div>
              <div style={{ fontWeight: 700, fontSize: 14.5 }}>
                {liveStudio
                  ? "Connected to Local WarmKnock SQLite Studio"
                  : "Interactive Studio Sandbox · Built-In Startup Queue"}
              </div>
              <div style={{ fontSize: 12.5, color: "var(--wk-ink-soft)" }}>
                {eduWarning ||
                  "Draft-only mode enforced: edit notes, verify 1-page Typst briefs, and open Gmail compose manually."}
              </div>
            </div>
          </div>

          <button
            type="button"
            className="wk-cmdk-btn"
            onClick={() => onSwitchView("overview")}
          >
            ← Back to Overview
          </button>
        </div>

        {/* VIEW 1: TRIAGE */}
        {activeView === "triage" && selected ? (
          <div className="wk-triage-grid">
            {/* Queue Column */}
            <aside className="wk-studio-pane">
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
              >
                <strong style={{ fontSize: 14 }}>Startup Queue</strong>
                <span className="wk-version-pill">{companies.length} targets</span>
              </div>

              <div className="wk-queue-list" data-lenis-prevent role="listbox">
                {companies.map((co, idx) => (
                  <button
                    key={co.domain}
                    type="button"
                    role="option"
                    aria-selected={idx === selectedIdx}
                    className={`wk-queue-btn ${idx === selectedIdx ? "is-selected" : ""}`}
                    onClick={() => {
                      setSelectedIdx(idx);
                      setSaveFeedback("");
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 8,
                        marginBottom: 4,
                      }}
                    >
                      <span style={{ fontWeight: 700, fontSize: 13.5 }}>{co.company_name}</span>
                      <span className="wk-kbd">{co.stage || "drafted"}</span>
                    </div>
                    <div
                      style={{
                        fontFamily: "var(--font-mono)",
                        fontSize: 11,
                        color: "var(--wk-ink-muted)",
                      }}
                    >
                      {co.top_signal}
                    </div>
                  </button>
                ))}
              </div>
            </aside>

            {/* Draft Editor Column */}
            <section className="wk-studio-pane">
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  flexWrap: "wrap",
                }}
              >
                <div>
                  <strong style={{ fontSize: 15.5 }}>
                    {selected.company_name} · {selected.domain}
                  </strong>
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontSize: 11,
                      color: "var(--wk-ink-muted)",
                    }}
                  >
                    Recommended window: {selected.send_window}
                  </div>
                </div>

                <div style={{ display: "inline-flex", gap: 6, flexWrap: "wrap" }}>
                  <span className="wk-guardrail-pill">{selected.word_count} words</span>
                  <span
                    className="wk-guardrail-pill"
                    style={
                      liveTriageLint.clean
                        ? undefined
                        : {
                            background: "var(--wk-coral-bg)",
                            borderColor: "var(--wk-coral-rim)",
                            color: "#993B2E",
                          }
                    }
                  >
                    {liveTriageLint.clean
                      ? "✓ Clean prose"
                      : `${liveTriageLint.issue_count} lint flag`}
                  </span>
                </div>
              </div>

              <label className="wk-field-label" htmlFor="wk-to-input">
                Recipient Email
              </label>
              <input
                id="wk-to-input"
                className="wk-input"
                value={selected.to_email}
                onChange={(e) => patchSelected({ to_email: e.target.value })}
              />

              <label className="wk-field-label" htmlFor="wk-subj-input">
                Subject Line
              </label>
              <input
                id="wk-subj-input"
                className="wk-input"
                value={selected.subject}
                onChange={(e) => patchSelected({ subject: e.target.value })}
              />

              <label className="wk-field-label" htmlFor="wk-note-input">
                Benchmark / Repro Note (Injected into 1-Page PDF)
              </label>
              <input
                id="wk-note-input"
                className="wk-input"
                value={selected.note}
                onChange={(e) => patchSelected({ note: e.target.value })}
              />

              <label className="wk-field-label" htmlFor="wk-body-input">
                Plain-Text Outreach Draft
              </label>
              <textarea
                id="wk-body-input"
                className="wk-textarea"
                data-lenis-prevent
                value={selected.body}
                onChange={(e) => patchSelected({ body: e.target.value })}
              />

              <div
                style={{
                  marginTop: 14,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 10,
                  flexWrap: "wrap",
                }}
              >
                <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <button type="button" className="wk-cta-3d" onClick={handleSaveDraft}>
                    Save Draft
                  </button>
                  <a
                    href={selected.compose_url}
                    target="_blank"
                    rel="noreferrer"
                    className="wk-cmdk-btn"
                    style={{ fontWeight: 600 }}
                  >
                    Open Gmail Compose ↗
                  </a>
                </div>
                {saveFeedback ? (
                  <span
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontSize: 11.5,
                      color: "var(--wk-amber-ink)",
                    }}
                  >
                    {saveFeedback}
                  </span>
                ) : null}
              </div>
            </section>

            {/* 1-Page Typst Brief Preview Column (unmounts cleanly when leaving Triage) */}
            <section className="wk-studio-pane">
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  flexWrap: "wrap",
                  marginBottom: 12,
                }}
              >
                <strong style={{ fontSize: 14 }}>1-Page Typst Brief</strong>
                <div style={{ display: "flex", gap: 5, flexWrap: "wrap" }}>
                  {PDF_THEMES.map((th) => (
                    <button
                      key={th.id}
                      type="button"
                      className={`wk-brief-theme-btn ${
                        selected.theme === th.id ? "is-active" : ""
                      }`}
                      onClick={() => patchSelected({ theme: th.id as PdfThemeId })}
                    >
                      {th.label}
                    </button>
                  ))}
                </div>
              </div>

              {liveStudio ? (
                <iframe
                  title={`${selected.company_name} Typst brief preview`}
                  src={`./api/pdf/${encodeURIComponent(selected.domain)}?theme=${encodeURIComponent(
                    selected.theme
                  )}`}
                  data-lenis-prevent
                  style={{
                    width: "100%",
                    height: 460,
                    border: "1px solid var(--wk-border)",
                    borderRadius: 12,
                    background: "var(--wk-cream)",
                  }}
                />
              ) : (
                <div
                  style={{
                    borderRadius: 14,
                    border: "1px solid var(--wk-border-strong)",
                    background: "var(--wk-cream-soft)",
                    padding: 20,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "flex-start",
                      borderBottom: "1px solid var(--wk-border)",
                      paddingBottom: 10,
                      marginBottom: 12,
                    }}
                  >
                    <div>
                      <div className="wk-mini-kicker">
                        TYPST VECTOR BRIEF · {selected.theme.replace("_", " ").toUpperCase()}
                      </div>
                      <div className="wk-mini-title" style={{ fontSize: "1.35rem" }}>
                        {selected.subject}
                      </div>
                    </div>
                    <span className="wk-mini-stamp">1 Page · ~78ms</span>
                  </div>

                  <p style={{ fontSize: 13, color: "var(--wk-ink-soft)", margin: "0 0 12px" }}>
                    <strong>Signal anchored:</strong> {selected.top_signal}
                  </p>
                  <p style={{ fontSize: 13, color: "var(--wk-ink)", margin: "0 0 14px" }}>
                    <strong>Key finding:</strong> {selected.note}
                  </p>

                  <div
                    style={{
                      padding: 12,
                      borderRadius: 10,
                      background: "var(--wk-almond)",
                      border: "1px solid var(--wk-border)",
                      fontFamily: "var(--font-mono)",
                      fontSize: 11,
                      color: "var(--wk-ink-soft)",
                    }}
                  >
                    Run <code>warmknock studio</code> locally to render live downloadable Typst
                    PDF bytes at <code>127.0.0.1:7842</code>.
                  </div>
                </div>
              )}
            </section>
          </div>
        ) : null}

        {/* VIEW 2: PIPELINE */}
        {activeView === "pipeline" ? (
          <div className="wk-kanban-grid" data-lenis-prevent>
            {PIPELINE_STAGES.map((stageObj, stageIdx) => {
              const items = companies.filter((c) => (c.stage || "drafted") === stageObj.id);
              return (
                <section key={stageObj.id} className="wk-kanban-col">
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      paddingBottom: 8,
                      borderBottom: "1px solid var(--wk-border-strong)",
                    }}
                  >
                    <strong style={{ fontSize: 13.5 }}>{stageObj.label}</strong>
                    <span className="wk-kbd">{items.length}</span>
                  </div>

                  {items.map((co) => (
                    <article key={co.domain} className="wk-kanban-card">
                      <div style={{ fontWeight: 700, fontSize: 14 }}>{co.company_name}</div>
                      <div
                        style={{
                          fontFamily: "var(--font-mono)",
                          fontSize: 11,
                          color: "var(--wk-ink-muted)",
                          margin: "3px 0 8px",
                        }}
                      >
                        {co.top_signal}
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
                        <button
                          type="button"
                          className="wk-kbd"
                          style={{ cursor: "pointer" }}
                          onClick={() => {
                            const idx = companies.findIndex((x) => x.domain === co.domain);
                            if (idx >= 0) setSelectedIdx(idx);
                            onSwitchView("triage");
                          }}
                        >
                          Inspect
                        </button>

                        <div style={{ display: "inline-flex", gap: 4 }}>
                          {stageIdx > 0 ? (
                            <button
                              type="button"
                              className="wk-kbd"
                              style={{ cursor: "pointer" }}
                              aria-label={`Move ${co.company_name} back`}
                              onClick={() =>
                                handleMoveStage(co.domain, PIPELINE_STAGES[stageIdx - 1].id)
                              }
                            >
                              ←
                            </button>
                          ) : null}
                          {stageIdx < PIPELINE_STAGES.length - 1 ? (
                            <button
                              type="button"
                              className="wk-kbd"
                              style={{ cursor: "pointer" }}
                              aria-label={`Advance ${co.company_name}`}
                              onClick={() =>
                                handleMoveStage(co.domain, PIPELINE_STAGES[stageIdx + 1].id)
                              }
                            >
                              →
                            </button>
                          ) : null}
                        </div>
                      </div>
                    </article>
                  ))}
                </section>
              );
            })}
          </div>
        ) : null}

        {/* VIEW 3: DRAFT PROSE LINT */}
        {activeView === "lint" ? (
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(310px, 1fr))",
              gap: 20,
            }}
          >
            <section className="wk-studio-pane">
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  flexWrap: "wrap",
                  marginBottom: 10,
                }}
              >
                <strong style={{ fontSize: 15 }}>O(N) Draft Prose Linter</strong>
                <div style={{ display: "inline-flex", gap: 6 }}>
                  {(["auto", "short", "document"] as const).map((ctx) => (
                    <button
                      key={ctx}
                      type="button"
                      className={`wk-brief-theme-btn ${lintContext === ctx ? "is-active" : ""}`}
                      onClick={() => setLintContext(ctx)}
                    >
                      {ctx}
                    </button>
                  ))}
                </div>
              </div>

              <textarea
                className="wk-textarea"
                style={{ minHeight: 230 }}
                data-lenis-prevent
                aria-label="Draft prose to inspect"
                value={lintInput}
                onChange={(e) => setLintInput(e.target.value)}
              />

              <div style={{ marginTop: 12, display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="wk-cmdk-btn"
                  onClick={() => setLintInput(companies[0]?.body || "")}
                >
                  Load Clean 76w Draft
                </button>
                <button
                  type="button"
                  className="wk-cmdk-btn"
                  onClick={() =>
                    setLintInput(
                      [
                        "Hi Founder,",
                        "",
                        "I hope this email finds you well! I am thrilled to reach out because your cutting-edge platform stands as a testament to modern infrastructure — it is not just fast, it is transformative.",
                        "",
                        "The best part: I would love to pick your brain for 15 minutes.",
                      ].join("\n")
                    )
                  }
                >
                  Test Pattern Flags
                </button>
              </div>
            </section>

            <section className="wk-studio-pane">
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  marginBottom: 14,
                }}
              >
                <strong style={{ fontSize: 15 }}>Inspection Report</strong>
                <span className="wk-version-pill">
                  {lintReport.word_count}w · {lintReport.scan_ms}ms
                </span>
              </div>

              {lintReport.clean ? (
                <div
                  style={{
                    padding: 18,
                    borderRadius: 14,
                    background: "var(--wk-amber-bg)",
                    border: "1px solid var(--wk-amber-rim)",
                    color: "var(--wk-amber-ink)",
                    fontWeight: 600,
                  }}
                >
                  ✓ 0 lint warnings. Concrete phrasing, clean punctuation, ready for human review.
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {lintReport.issues.map((issue, i) => (
                    <div
                      key={`${issue.pattern}-${issue.line_number}-${i}`}
                      style={{
                        padding: 12,
                        borderRadius: 12,
                        background: "var(--wk-coral-bg)",
                        border: "1px solid var(--wk-coral-rim)",
                      }}
                    >
                      <div
                        style={{
                          fontFamily: "var(--font-mono)",
                          fontSize: 11,
                          fontWeight: 700,
                          color: "#993B2E",
                        }}
                      >
                        Line {issue.line_number} · [{issue.pattern}] matched &ldquo;{issue.matched}
                        &rdquo;
                      </div>
                      <div style={{ fontSize: 13, color: "var(--wk-ink)", marginTop: 4 }}>
                        {issue.fix}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        ) : null}
      </div>
    </main>
  );
};
