import React, { useEffect, useMemo, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { MotionCopyButton } from "./MotionCopyButton";
import { useMotion } from "../motion/MotionContext";
import { PdfThemeId } from "../lib/studioApi";

gsap.registerPlugin(ScrollTrigger);

export type BuilderGoalId = "roles" | "oss" | "freelance" | "campus";

interface GoalStorySpec {
  id: BuilderGoalId;
  pillLabel: string;
  logo: string;
  themeId: PdfThemeId;
  defaultRepoTag: string;
  issueNumber: string;
  plainProblem: string;
  yourPastProject: string;
  simpleIdea: string;
  emailSubject: string;
  recipientLabel: string;
}

const GOAL_STORIES: GoalStorySpec[] = [
  {
    id: "roles",
    pillLabel: "Startup Roles",
    logo: "./logos/ycombinator.svg",
    themeId: "stripe_rfc",
    defaultRepoTag: "your-startup/web-app",
    issueNumber: "Issue #142",
    plainProblem: "Dashboard pauses for a moment when waking an old tab",
    yourPastProject: "Sped up a slow React dashboard in a class project",
    simpleIdea: "Load saved items in the background so clicks stay instant",
    emailSubject: "Tested a small fix for tab wake-up (#142) + 1-page note",
    recipientLabel: "Engineering Founder",
  },
  {
    id: "oss",
    pillLabel: "Open-Source PRs",
    logo: "./logos/github.svg",
    themeId: "academic_systems",
    defaultRepoTag: "open-source/cli",
    issueNumber: "Issue #89",
    plainProblem: "Large folders use too much memory during local scan",
    yourPastProject: "Fixed memory spikes in a side-project file scanner",
    simpleIdea: "Read files in small chunks so big folders never freeze",
    emailSubject: "Reproduced issue #89 locally + clean 1-page repro note",
    recipientLabel: "Repo Maintainer",
  },
  {
    id: "freelance",
    pillLabel: "Freelance Audits",
    logo: "./logos/gdocs.svg",
    themeId: "arch_matrix",
    defaultRepoTag: "client-app/storefront",
    issueNumber: "UX & Speed Check",
    plainProblem: "Mobile checkout images flash blank on slow Wi-Fi",
    yourPastProject: "Cut mobile page load time in half for 3 client sites",
    simpleIdea: "Preload checkout thumbnails so the cart feels instant",
    emailSubject: "Quick mobile checkout speed win + 1-page visual audit",
    recipientLabel: "Product Lead",
  },
  {
    id: "campus",
    pillLabel: "Campus & Grants",
    logo: "./logos/gmail.svg",
    themeId: "linear_minimal",
    defaultRepoTag: "dev-tools/sdk",
    issueNumber: "Release v2.4",
    plainProblem: "New SDK launched without a beginner starter template",
    yourPastProject: "Ran a 60-student weekend build workshop on campus",
    simpleIdea: "Host a hands-on student build lab + ship a starter repo",
    emailSubject: "60-builder campus lab idea for your v2.4 SDK launch",
    recipientLabel: "DevRel Team",
  },
];

const USE_CASES = [
  {
    title: "Startup Internships & Roles",
    sub: "Skip the 1,000-resume pile",
    logos: ["./logos/ycombinator.svg", "./logos/github.svg", "./logos/gdocs.svg"],
  },
  {
    title: "First Open-Source PR",
    sub: "Pick issues nobody claimed",
    logos: ["./logos/github.svg", "./logos/vscode.svg", "./logos/zed.svg"],
  },
  {
    title: "Freelance & Design Audits",
    sub: "Show value before the call",
    logos: ["./logos/gdocs.svg", "./logos/notion.svg", "./logos/gmail.svg"],
  },
  {
    title: "Hackathons & Campus Labs",
    sub: "Pitch sponsors with a real plan",
    logos: ["./logos/claude.svg", "./logos/gemini.svg", "./logos/windsurf.svg"],
  },
];

interface LiveShowcaseTrackProps {
  selectedDomain: string;
  selectedGoal: BuilderGoalId;
  onSelectGoal: (goal: BuilderGoalId) => void;
  repoSlug: string;
  liveStudio: boolean;
}

export const LiveShowcaseTrack: React.FC<LiveShowcaseTrackProps> = ({
  selectedDomain,
  selectedGoal,
  onSelectGoal,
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

  const activeStory = useMemo(
    () => GOAL_STORIES.find((g) => g.id === selectedGoal) || GOAL_STORIES[0],
    [selectedGoal]
  );

  const customTargetLabel = useMemo(() => {
    const trimmed = selectedDomain.trim().replace(/^https?:\/\//i, "").replace(/\/+$/, "");
    return trimmed || activeStory.defaultRepoTag;
  }, [selectedDomain, activeStory]);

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
  const pdfDomain = selectedDomain.trim() || "kestrel.dev";

  return (
    <section
      id="showcase"
      ref={sectionRef}
      className="wk-showcase-outer"
      aria-label="How WarmKnock works with your favorite tools"
    >
      <div className="wk-container wk-showcase-shell">
        {/* Plain-English Header + Universal Goal Picker */}
        <div className="wk-showcase-top">
          <div className="wk-showcase-heading-col">
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              How Ember Works For Any Target
            </span>

            <h2 className="wk-showcase-title">
              From your resume to a <em>warm founder reply.</em>
            </h2>

            <p className="wk-showcase-sub">
              Works with any startup domain or public GitHub repo. Pick what you are aiming for,
              and Ember connects the apps you already use to send one thoughtful note with proof.
            </p>
          </div>

          <div className="wk-showcase-controls-col">
            <div className="wk-showcase-picker-label">
              Pick your goal to preview the flow:
            </div>
            <div className="wk-showcase-filter-pills" role="group" aria-label="Choose builder goal">
              {GOAL_STORIES.map((item) => {
                const isSelected = item.id === activeStory.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`wk-target-chip ${isSelected ? "is-active" : ""}`}
                    onClick={() => onSelectGoal(item.id)}
                  >
                    <img
                      src={item.logo}
                      alt=""
                      width={16}
                      height={16}
                      loading="eager"
                      decoding="sync"
                    />
                    <span>{item.pillLabel}</span>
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
                  <span className="wk-app-squircle" title="Public GitHub Repos">
                    <img src="./logos/github.svg" alt="GitHub" width={22} height={22} />
                  </span>
                  <span className="wk-app-squircle" title="Startup Launch Feeds">
                    <img src="./logos/ycombinator.svg" alt="Y Combinator" width={22} height={22} />
                  </span>
                  <span className="wk-sc-flow-arrow" aria-hidden="true">→</span>
                  <span className="wk-app-squircle is-featured" title={activeStory.pillLabel}>
                    <img src={activeStory.logo} alt={activeStory.pillLabel} width={22} height={22} />
                  </span>
                </div>

                <div className="wk-sc-artifact-pill">
                  <div className="wk-sc-artifact-top">
                    <span className="wk-sc-open-dot" aria-hidden="true" />
                    <strong>
                      {customTargetLabel} · {activeStory.issueNumber}
                    </strong>
                    <span className="wk-mini-stamp">Nobody assigned</span>
                  </div>
                  <div className="wk-sc-artifact-body">
                    &ldquo;{activeStory.plainProblem}&rdquo;
                  </div>
                </div>
              </div>
            </div>

            <div className="wk-sc-copy">
              <div className="wk-sc-step-kicker">Step 01 · Any startup or repo</div>
              <h3 className="wk-sc-title">Spots a real problem nobody is fixing yet</h3>
              <p className="wk-sc-desc">
                Drop in any company domain or GitHub link. Ember checks their public issues and
                launches to find something small and genuinely helpful you can point out.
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
                      href={`./api/pdf/${encodeURIComponent(pdfDomain)}?theme=${activeStory.themeId}`}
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
                      <strong>Problem:</strong> {activeStory.plainProblem}
                    </span>
                  </li>
                  <li>
                    <span className="wk-sc-bullet is-slate" aria-hidden="true">★</span>
                    <span>
                      <strong>My past work:</strong> {activeStory.yourPastProject}
                    </span>
                  </li>
                  <li>
                    <span className="wk-sc-bullet is-amber" aria-hidden="true">✓</span>
                    <span>
                      <strong>Fix idea:</strong> {activeStory.simpleIdea}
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
                    <span className="wk-sc-gmail-to">To: {activeStory.recipientLabel}</span>
                    <span className="wk-sc-draft-lock">
                      <svg width="11" height="11" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                        <rect x="3" y="7" width="10" height="7" rx="2" stroke="currentColor" strokeWidth="1.6" />
                        <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" stroke="currentColor" strokeWidth="1.6" />
                      </svg>
                      Saved as Draft
                    </span>
                  </div>
                  <div className="wk-sc-gmail-subj">{activeStory.emailSubject}</div>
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
