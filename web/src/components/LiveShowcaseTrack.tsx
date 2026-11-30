import React, { useEffect, useMemo, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { MotionCopyButton } from "./MotionCopyButton";
import { useMotion } from "../motion/MotionContext";
import { PdfThemeId } from "../lib/studioApi";

gsap.registerPlugin(ScrollTrigger);

interface FriendlyExample {
  id: string;
  domain: string;
  companyName: string;
  logo: string;
  themeId: PdfThemeId;
  issueNumber: string;
  plainProblem: string;
  yourPastProject: string;
  simpleIdea: string;
  emailSubject: string;
  founderRole: string;
}

const EXAMPLES: FriendlyExample[] = [
  {
    id: "turso",
    domain: "turso.tech",
    companyName: "Turso",
    logo: "./logos/turso.svg",
    themeId: "linear_minimal",
    issueNumber: "Issue #819",
    plainProblem: "Database sync slows down on weak Wi-Fi",
    yourPastProject: "Built a fast file-sync tool in class",
    simpleIdea: "Send updates in small bundles instead of one by one",
    emailSubject: "Quick idea for Turso issue #819",
    founderRole: "Founder at Turso",
  },
  {
    id: "linear",
    domain: "linear.app",
    companyName: "Linear",
    logo: "./logos/linear.svg",
    themeId: "stripe_rfc",
    issueNumber: "Issue #312",
    plainProblem: "App pauses for a moment when waking an old tab",
    yourPastProject: "Sped up a slow React dashboard",
    simpleIdea: "Load saved items in the background so clicks stay instant",
    emailSubject: "Tested a small fix for Linear tab wake-up (#312)",
    founderRole: "Eng Lead at Linear",
  },
  {
    id: "posthog",
    domain: "posthog.com",
    companyName: "PostHog",
    logo: "./logos/posthog.svg",
    themeId: "academic_systems",
    issueNumber: "Issue #24108",
    plainProblem: "Busy pages use too much memory during recording",
    yourPastProject: "Fixed memory spikes in a browser side-project",
    simpleIdea: "Cap the queue size so heavy tabs never freeze",
    emailSubject: "Reproduced PostHog #24108 locally + 1-page note",
    founderRole: "Maintainer at PostHog",
  },
  {
    id: "raycast",
    domain: "raycast.com",
    companyName: "Raycast",
    logo: "./logos/raycast.svg",
    themeId: "arch_matrix",
    issueNumber: "Issue #14902",
    plainProblem: "Plugins take a beat to open on the first shortcut",
    yourPastProject: "Made a command-bar launcher open faster",
    simpleIdea: "Keep common plugin files ready before the first keystroke",
    emailSubject: "Small startup-speed win for Raycast (#14902)",
    founderRole: "Team at Raycast",
  },
];

const USE_CASES = [
  {
    title: "Startup Internships & Roles",
    sub: "Skip the 1,000-resume pile",
    logos: ["./logos/linear.svg", "./logos/turso.svg", "./logos/ycombinator.svg"],
  },
  {
    title: "First Open-Source PR",
    sub: "Pick issues nobody claimed",
    logos: ["./logos/github.svg", "./logos/posthog.svg", "./logos/vercel.svg"],
  },
  {
    title: "Freelance & Design Audits",
    sub: "Show value before the call",
    logos: ["./logos/raycast.svg", "./logos/stripe.svg", "./logos/notion.svg"],
  },
  {
    title: "Hackathons & Campus Labs",
    sub: "Pitch sponsors with a real plan",
    logos: ["./logos/cloudflare.svg", "./logos/claude.svg", "./logos/cursor.svg"],
  },
];

interface LiveShowcaseTrackProps {
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  repoSlug: string;
  liveStudio: boolean;
}

export const LiveShowcaseTrack: React.FC<LiveShowcaseTrackProps> = ({
  selectedDomain,
  onSelectDomain,
  repoSlug,
  liveStudio,
}) => {
  const sectionRef = useRef<HTMLElement | null>(null);
  const gridRef = useRef<HTMLDivElement | null>(null);
  const terminalBoxRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [cmdMode, setCmdMode] = useState<number>(0);

  const commands = useMemo(
    () => [
      { id: "skill", label: "Agent Skill (Free)", cmd: `npx skills add ${repoSlug}` },
      { id: "cli", label: "Python CLI", cmd: "uv tool install warmknock" },
      { id: "mcp", label: "MCP Server", cmd: "uvx --from warmknock warmknock-mcp" },
    ],
    [repoSlug]
  );

  const cleanSelected = selectedDomain.trim().toLowerCase();
  const activeExample = useMemo(() => {
    const found = EXAMPLES.find(
      (item) => cleanSelected.includes(item.domain) || item.domain.includes(cleanSelected)
    );
    return found || EXAMPLES[1];
  }, [cleanSelected]);

  useEffect(() => {
    const grid = gridRef.current;
    if (!grid || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const cards = gsap.utils.toArray<HTMLElement>("[data-showcase-card]", grid);
      cards.forEach((card, i) => {
        gsap.fromTo(
          card,
          { y: 32, scale: 0.98, autoAlpha: 0.55 },
          {
            y: 0,
            scale: 1,
            autoAlpha: 1,
            duration: 0.65,
            delay: (i % 2) * 0.08,
            ease: "power2.out",
            scrollTrigger: {
              trigger: card,
              start: "top 90%",
              toggleActions: "play none none reverse",
            },
          }
        );
      });
    }, sectionRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  const currentCmd = commands[cmdMode];

  return (
    <section
      id="showcase"
      ref={sectionRef}
      className="wk-showcase-outer"
      aria-label="How WarmKnock works with your favorite tools"
    >
      <div className="wk-container wk-showcase-shell">
        {/* Plain-English Header + Interactive Startup Picker */}
        <div className="wk-showcase-top">
          <div className="wk-showcase-heading-col">
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              How Ember Works For You
            </span>

            <h2 className="wk-showcase-title">
              From your resume to a <em>warm founder reply.</em>
            </h2>

            <p className="wk-showcase-sub">
              No cold spam and no scary setup. Pick a company you like, and Ember connects the apps
              you already use to send one thoughtful note with real proof.
            </p>
          </div>

          <div className="wk-showcase-controls-col">
            <div className="wk-showcase-picker-label">
              Click a company to preview the flow:
            </div>
            <div className="wk-showcase-filter-pills" role="group" aria-label="Choose example company">
              {EXAMPLES.map((item) => {
                const isSelected = item.id === activeExample.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`wk-target-chip ${isSelected ? "is-active" : ""}`}
                    onClick={() => onSelectDomain(item.domain)}
                  >
                    <img
                      src={item.logo}
                      alt=""
                      width={16}
                      height={16}
                      loading="eager"
                      decoding="sync"
                    />
                    <span>{item.companyName}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* 4 Visual Mascot + Real App Icon Story Cards */}
        <div ref={gridRef} className="wk-showcase-track">
          {/* STEP 1: Spot an open problem */}
          <article className="wk-showcase-card" data-showcase-card>
            <div className="wk-sc-visual-stage wk-sc-stage-scan">
              <div className="wk-sc-mascot-hero wk-mascot-glow">
                <picture>
                  <source srcSet="./mascot/mascot-scan.webp" type="image/webp" />
                  <img
                    src="./mascot/mascot-scan.png"
                    alt="Ember looking through a magnifying glass"
                    width={86}
                    height={86}
                    loading="lazy"
                    decoding="async"
                  />
                </picture>
              </div>

              <div className="wk-sc-visual-stack">
                <div className="wk-sc-icon-cluster" aria-label="Sources scanned">
                  <span className="wk-app-squircle" title="GitHub Issues">
                    <img src="./logos/github.svg" alt="GitHub" width={22} height={22} />
                  </span>
                  <span className="wk-app-squircle" title="Y Combinator Launches">
                    <img src="./logos/ycombinator.svg" alt="Y Combinator" width={22} height={22} />
                  </span>
                  <span className="wk-sc-flow-arrow" aria-hidden="true">→</span>
                  <span className="wk-app-squircle is-featured" title={activeExample.companyName}>
                    <img src={activeExample.logo} alt={activeExample.companyName} width={22} height={22} />
                  </span>
                </div>

                <div className="wk-sc-artifact-pill">
                  <div className="wk-sc-artifact-top">
                    <span className="wk-sc-open-dot" aria-hidden="true" />
                    <strong>
                      {activeExample.companyName} · {activeExample.issueNumber}
                    </strong>
                    <span className="wk-mini-stamp">Nobody assigned</span>
                  </div>
                  <div className="wk-sc-artifact-body">
                    &ldquo;{activeExample.plainProblem}&rdquo;
                  </div>
                </div>
              </div>
            </div>

            <div className="wk-sc-copy">
              <div className="wk-sc-step-kicker">Step 01 · Find an opening</div>
              <h3 className="wk-sc-title">Spots a real problem nobody is fixing yet</h3>
              <p className="wk-sc-desc">
                Instead of guessing from a careers page, Ember checks public GitHub issues and
                startup launches to find something small and genuinely helpful you can point out.
              </p>
            </div>
          </article>

          {/* STEP 2: Stamp a 1-page visual sheet */}
          <article className="wk-showcase-card" data-showcase-card>
            <div className="wk-sc-visual-stage wk-sc-stage-stamp">
              <div className="wk-sc-mascot-hero wk-mascot-glow">
                <picture>
                  <source srcSet="./mascot/mascot-stamp.webp" type="image/webp" />
                  <img
                    src="./mascot/mascot-stamp.png"
                    alt="Ember stamping a clean 1-page proof note"
                    width={86}
                    height={86}
                    loading="lazy"
                    decoding="async"
                  />
                </picture>
              </div>

              <div className="wk-sc-paper-sheet" aria-label="1-page visual note preview">
                <div className="wk-sc-paper-head">
                  <span className="wk-sc-paper-brand">
                    <img src="./logos/gdocs.svg" alt="" width={15} height={15} />
                    <span>1-Page Proof PDF</span>
                  </span>
                  {liveStudio ? (
                    <a
                      href={`./api/pdf/${encodeURIComponent(activeExample.domain)}?theme=${activeExample.themeId}`}
                      target="_blank"
                      rel="noreferrer"
                      className="wk-sc-pdf-link"
                    >
                      Open PDF ↗
                    </a>
                  ) : (
                    <span className="wk-mini-stamp">15-sec read</span>
                  )}
                </div>

                <ul className="wk-sc-paper-lines">
                  <li>
                    <span className="wk-sc-bullet is-coral" aria-hidden="true">!</span>
                    <span>
                      <strong>Problem:</strong> {activeExample.plainProblem}
                    </span>
                  </li>
                  <li>
                    <span className="wk-sc-bullet is-slate" aria-hidden="true">★</span>
                    <span>
                      <strong>My past work:</strong> {activeExample.yourPastProject}
                    </span>
                  </li>
                  <li>
                    <span className="wk-sc-bullet is-amber" aria-hidden="true">✓</span>
                    <span>
                      <strong>Fix idea:</strong> {activeExample.simpleIdea}
                    </span>
                  </li>
                </ul>
              </div>
            </div>

            <div className="wk-sc-copy">
              <div className="wk-sc-step-kicker">Step 02 · Match your resume</div>
              <h3 className="wk-sc-title">Turns your past work into a neat 1-page PDF</h3>
              <p className="wk-sc-desc">
                Matches that open issue with a real project from your resume and lays it out onto
                one clean page a busy founder can read on their phone in 15 seconds.
              </p>
            </div>
          </article>

          {/* STEP 3: Save a short Gmail draft */}
          <article className="wk-showcase-card" data-showcase-card>
            <div className="wk-sc-visual-stage wk-sc-stage-deliver">
              <div className="wk-sc-mascot-hero wk-mascot-glow">
                <picture>
                  <source srcSet="./mascot/mascot-deliver.webp" type="image/webp" />
                  <img
                    src="./mascot/mascot-deliver.png"
                    alt="Ember holding a sealed letter"
                    width={86}
                    height={86}
                    loading="lazy"
                    decoding="async"
                  />
                </picture>
              </div>

              <div className="wk-sc-visual-stack">
                <div className="wk-sc-icon-cluster" aria-label="Drafting tools">
                  <span className="wk-app-squircle" title="Claude Code">
                    <img src="./logos/claude.svg" alt="Claude" width={20} height={20} />
                  </span>
                  <span className="wk-app-squircle" title="Cursor">
                    <img src="./logos/cursor.svg" alt="Cursor" width={20} height={20} />
                  </span>
                  <span className="wk-app-squircle" title="Gemini CLI">
                    <img src="./logos/gemini.svg" alt="Gemini" width={20} height={20} />
                  </span>
                  <span className="wk-app-squircle" title="Windsurf">
                    <img src="./logos/windsurf.svg" alt="Windsurf" width={20} height={20} />
                  </span>
                  <span className="wk-sc-flow-arrow" aria-hidden="true">→</span>
                  <span className="wk-app-squircle is-featured" title="Gmail Drafts">
                    <img src="./logos/gmail.svg" alt="Gmail" width={21} height={21} />
                  </span>
                </div>

                <div className="wk-sc-gmail-card">
                  <div className="wk-sc-gmail-top">
                    <span className="wk-sc-gmail-to">To: {activeExample.founderRole}</span>
                    <span className="wk-sc-draft-lock">
                      <svg width="11" height="11" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                        <rect x="3" y="7" width="10" height="7" rx="2" stroke="currentColor" strokeWidth="1.6" />
                        <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" stroke="currentColor" strokeWidth="1.6" />
                      </svg>
                      Saved as Draft
                    </span>
                  </div>
                  <div className="wk-sc-gmail-subj">{activeExample.emailSubject}</div>
                  <div className="wk-sc-gmail-tags">
                    <span>~75 words</span>
                    <span>·</span>
                    <span>Sounds like you</span>
                    <span>·</span>
                    <span>You press Send</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="wk-sc-copy">
              <div className="wk-sc-step-kicker">Step 03 · Safe in Gmail Drafts</div>
              <h3 className="wk-sc-title">Writes a short, human note you review first</h3>
              <p className="wk-sc-desc">
                Strips out robotic buzzwords and saves a friendly 75-word email inside your Gmail
                Drafts with the 1-page PDF attached. WarmKnock never sends emails behind your back.
              </p>
            </div>
          </article>

          {/* STEP 4: Works for every kind of builder goal */}
          <article className="wk-showcase-card" data-showcase-card>
            <div className="wk-sc-visual-stage wk-sc-stage-knock">
              <div className="wk-sc-mascot-hero wk-mascot-glow">
                <picture>
                  <source srcSet="./mascot/mascot-knock.webp" type="image/webp" />
                  <img
                    src="./mascot/mascot-knock.png"
                    alt="Ember knocking warmly on a door"
                    width={86}
                    height={86}
                    loading="lazy"
                    decoding="async"
                  />
                </picture>
              </div>

              <div className="wk-sc-usecase-grid" aria-label="Ways people use WarmKnock">
                {USE_CASES.map((uc) => (
                  <div key={uc.title} className="wk-sc-usecase-tile">
                    <div className="wk-sc-usecase-logos">
                      {uc.logos.map((src) => (
                        <img key={src} src={src} alt="" width={16} height={16} loading="lazy" />
                      ))}
                    </div>
                    <div className="wk-sc-usecase-title">{uc.title}</div>
                    <div className="wk-sc-usecase-sub">{uc.sub}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="wk-sc-copy">
              <div className="wk-sc-step-kicker">Step 04 · Built for real replies</div>
              <h3 className="wk-sc-title">Works for jobs, open source, or freelance</h3>
              <p className="wk-sc-desc">
                Whether you want a startup internship, your first merged pull request, or a paid
                audit, showing you already looked at their product gets replies cold blasts never do.
              </p>
            </div>
          </article>
        </div>

        {/* Compact Bottom Editor -> Inbox & Docs Workflow Strip */}
        <div className="wk-showcase-card-dark wk-sc-bottom-bar">
          <div className="wk-sc-bottom-left">
            <div className="wk-sc-bottom-title">
              One prompt in your editor. Ready in your inbox &amp; docs.
            </div>

            <div className="wk-sc-bridge-rows" aria-label="How your tools connect">
              <div className="wk-sc-bridge-group">
                <span className="wk-sc-bridge-label">Run in any coding agent or IDE</span>
                <div className="wk-sc-agent-logos">
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/claude.svg" alt="" width={16} height={16} />
                    <span>Claude Code</span>
                  </span>
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/cursor.svg" alt="" width={16} height={16} />
                    <span>Cursor</span>
                  </span>
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/gemini.svg" alt="" width={16} height={16} />
                    <span>Gemini CLI</span>
                  </span>
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/windsurf.svg" alt="" width={16} height={16} />
                    <span>Windsurf</span>
                  </span>
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/openai.svg" alt="" width={16} height={16} />
                    <span>Codex</span>
                  </span>
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/vscode.svg" alt="" width={16} height={16} />
                    <span>VS Code</span>
                  </span>
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/copilot.svg" alt="" width={16} height={16} />
                    <span>Copilot</span>
                  </span>
                  <span className="wk-sc-agent-chip">
                    <img src="./logos/zed.svg" alt="" width={16} height={16} />
                    <span>Zed</span>
                  </span>
                </div>
              </div>

              <div className="wk-sc-bridge-group">
                <span className="wk-sc-bridge-label">Creates for you</span>
                <div className="wk-sc-agent-logos">
                  <span className="wk-sc-agent-chip is-output">
                    <img src="./logos/github.svg" alt="" width={16} height={16} />
                    <span>Open issue match</span>
                  </span>
                  <span className="wk-sc-agent-chip is-output">
                    <img src="./logos/gmail.svg" alt="" width={16} height={16} />
                    <span>Gmail draft</span>
                  </span>
                  <span className="wk-sc-agent-chip is-output">
                    <img src="./logos/gdocs.svg" alt="" width={16} height={16} />
                    <span>Docs call-prep</span>
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="wk-sc-bottom-right">
            <div className="wk-cmd-switches" role="group" aria-label="Install mode">
              {commands.map((item, idx) => (
                <button
                  key={item.id}
                  type="button"
                  className={`wk-cmd-switch ${cmdMode === idx ? "is-active" : ""}`}
                  onClick={() => setCmdMode(idx)}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <div
              ref={terminalBoxRef}
              className="wk-sc-terminal-box wk-showcase-cmd-bar wk-cmd-shimmer-host"
            >
              <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
              <code className="wk-cmd-code" data-shimmer-code>
                $ {currentCmd.cmd}
              </code>
              <MotionCopyButton
                text={currentCmd.cmd}
                variant="mocha"
                size="sm"
                shimmerTargetRef={terminalBoxRef}
                ariaLabel="Copy install command"
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
