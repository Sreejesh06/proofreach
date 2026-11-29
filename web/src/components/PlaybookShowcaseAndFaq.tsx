import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { SplitHeadline, SplitLine } from "../motion/primitives";
import { useMotion } from "../motion/MotionContext";

interface PlaybookSpec {
  id: string;
  title: string;
  wordCap: string;
  themeName: string;
  summary: string;
  signalSource: string;
  sampleSubject: string;
  deliverable: string;
}

const PLAYBOOKS: PlaybookSpec[] = [
  {
    id: "internship",
    title: "Engineering Internship",
    wordCap: "65 to 90 words",
    themeName: "Linear Minimal",
    summary:
      "Pairs one shipped systems or product project from your CV with an unclaimed GitHub issue on a seed or Series A engineering team.",
    signalSource: "Open repo issues with 0 competing PRs + recent release tags",
    sampleSubject: "Turso WAL frame batching on high-RTT links",
    deliverable: "1-page benchmark + architecture note PDF",
  },
  {
    id: "freelance",
    title: "Scoped Freelance Audit",
    wordCap: "70 to 95 words",
    themeName: "Arch Matrix",
    summary:
      "Packages a concrete weekend reliability, latency, or onboarding teardown with clear scope boundaries and rollback steps.",
    signalSource: "SDK cold-start traces, public docs friction, and worker queue limits",
    sampleSubject: "Raycast extension worker V8 snapshot warm-up note",
    deliverable: "1-page failure-mode & latency matrix PDF",
  },
  {
    id: "oss",
    title: "OSS First Pull Request",
    wordCap: "60 to 85 words",
    themeName: "Academic Systems",
    summary:
      "Helps you pick an unclaimed issue, verify tests locally by hand, and send maintainers a concise note with full tool disclosure.",
    signalSource: "Maintainer help-wanted labels + local reproduction logs",
    sampleSubject: "PostHog rrweb batch flusher memory cap (issue 24108)",
    deliverable: "Verified PR link + transparent disclosure footer",
  },
  {
    id: "sponsor",
    title: "Hackathon & Lab Sponsor",
    wordCap: "70 to 95 words",
    themeName: "Stripe RFC",
    summary:
      "Connects developer-tools founders with student builders running hands-on workshops around their SDK or CLI.",
    signalSource: "New SDK launches, DevRel changelog posts, and community templates",
    sampleSubject: "60-builder systems workshop running live on libSQL replicas",
    deliverable: "1-page workshop lab spec & builder breakdown PDF",
  },
];

const FAQ_ITEMS = [
  {
    q: "Does WarmKnock ever send emails automatically in the background?",
    a: "Never. WarmKnock only creates drafts via Gmail's draft endpoint or opens a pre-filled compose tab. There is no background send loop, sequence scheduler, or bulk blast command in the codebase.",
  },
  {
    q: "Why does it cost $0 in extra API keys?",
    a: "When installed as an agent skill or MCP server inside Claude Code, Cursor, Codex, or Gemini CLI, your existing coding agent performs the reasoning while WarmKnock handles safe public fetching, SQLite deduplication, prose linting, and local Typst PDF rendering.",
  },
  {
    q: "How fast is the 1-page PDF compiler, and does it phone home?",
    a: "WarmKnock compiles Typst templates locally in roughly 70 to 90 milliseconds without launching a headless browser or calling any external rendering API. Offline SIL Open Font License fonts ship inside the repository.",
  },
  {
    q: "How does WarmKnock prevent prompt injection or SSRF from untrusted startup pages?",
    a: "Every public web fetch resolves DNS first and blocks loopback, link-local, cloud metadata, and private IP ranges, disables unsafe redirects, enforces strict byte caps, and wraps scraped snippets inside untrusted data fences.",
  },
  {
    q: "What does the Draft Prose Linter check?",
    a: "It runs in O(N) linear time across 19 named patterns: AI filler words, throat-clearing openers, binary contrasts, dramatic colon reveals, mid-sentence bolding clutter, and em-dash overuse, returning specific line fixes without rewriting your voice.",
  },
  {
    q: "How does the OSS First PR playbook respect open-source maintainers?",
    a: "It caps word count tightly, requires a real pull request URL that you tested locally by hand, and appends an honest disclosure line noting that WarmKnock organized repo signals while code and tests were verified manually.",
  },
];

export const PlaybookShowcaseAndFaq: React.FC = () => {
  const [activeIdx, setActiveIdx] = useState(0);
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const [hoverPaused, setHoverPaused] = useState(false);
  const progressRefs = useRef<(HTMLDivElement | null)[]>([]);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    progressRefs.current.forEach((el, idx) => {
      if (!el) return;
      gsap.killTweensOf(el);
      gsap.set(el, { scaleX: idx < activeIdx ? 1 : 0 });
    });

    const current = progressRefs.current[activeIdx];
    if (!current || reducedMotion || freezeSeconds !== null || hoverPaused) {
      if (current) gsap.set(current, { scaleX: 0.65 });
      return;
    }

    const tween = gsap.fromTo(
      current,
      { scaleX: 0 },
      {
        scaleX: 1,
        duration: 4.2,
        ease: "none",
        onComplete: () => {
          setActiveIdx((prev) => (prev + 1) % PLAYBOOKS.length);
        },
      }
    );

    return () => {
      tween.kill();
    };
  }, [activeIdx, hoverPaused, reducedMotion, freezeSeconds]);

  const active = PLAYBOOKS[activeIdx];

  return (
    <section id="playbooks" className="wk-playbooks-section">
      <div className="wk-container">
        <span className="wk-eyebrow">
          <span className="wk-eyebrow-dot" />
          Four Tuned Playbooks
        </span>
        <SplitHeadline
          as="h2"
          className="wk-section-title"
          ariaLabel="Built for internships, audits, OSS PRs, and builder labs."
        >
          <SplitLine>
            Built for internships, audits, <em>OSS PRs, and labs.</em>
          </SplitLine>
        </SplitHeadline>
        <p className="wk-section-sub">
          Each playbook enforces its own word budget, Typst layout defaults, and verification
          checks so your note matches how engineering leaders actually read.
        </p>

        <div
          onMouseEnter={() => setHoverPaused(true)}
          onMouseLeave={() => setHoverPaused(false)}
        >
          <div className="wk-playbook-tabs" role="tablist" aria-label="Outreach playbooks">
            {PLAYBOOKS.map((pb, idx) => (
              <button
                key={pb.id}
                type="button"
                role="tab"
                aria-selected={activeIdx === idx}
                className={`wk-act-pill ${activeIdx === idx ? "is-active" : ""}`}
                onClick={() => setActiveIdx(idx)}
              >
                <div className="wk-act-pill-top">
                  <span>{pb.wordCap}</span>
                  <span>0{idx + 1}</span>
                </div>
                <div className="wk-act-pill-title">{pb.title}</div>
                <div className="wk-act-progress-track" aria-hidden="true">
                  <div
                    ref={(el) => {
                      progressRefs.current[idx] = el;
                    }}
                    className="wk-act-progress-fill"
                  />
                </div>
              </button>
            ))}
          </div>

          <div className="wk-playbook-card">
            <div>
              <div
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 11.5,
                  color: "var(--wk-terracotta)",
                  textTransform: "uppercase",
                  letterSpacing: "0.04em",
                  fontWeight: 600,
                }}
              >
                Default Theme · {active.themeName} · {active.wordCap}
              </div>
              <h3
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "2rem",
                  margin: "8px 0 10px",
                  lineHeight: 1.1,
                }}
              >
                {active.title}
              </h3>
              <p style={{ margin: "0 0 16px", color: "var(--wk-ink-soft)", fontSize: 15 }}>
                {active.summary}
              </p>
              <div
                style={{
                  padding: "11px 14px",
                  borderRadius: 12,
                  background: "var(--wk-almond)",
                  border: "1px solid var(--wk-border)",
                  fontSize: 13,
                  color: "var(--wk-ink)",
                }}
              >
                <strong>Primary signal source:</strong> {active.signalSource}
              </div>
            </div>

            <div
              style={{
                borderRadius: 18,
                background: "var(--wk-mocha)",
                color: "var(--wk-mocha-ink)",
                padding: 20,
                border: "1px solid var(--wk-mocha-border)",
              }}
            >
              <div
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 10.5,
                  color: "#F8CE97",
                  textTransform: "uppercase",
                  letterSpacing: "0.05em",
                  marginBottom: 6,
                }}
              >
                Sample Subject Line
              </div>
              <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 14 }}>
                {active.sampleSubject}
              </div>
              <div
                style={{
                  paddingTop: 12,
                  borderTop: "1px solid var(--wk-mocha-border)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  fontFamily: "var(--font-mono)",
                  fontSize: 11.5,
                  color: "var(--wk-mocha-muted)",
                }}
              >
                <span>{active.deliverable}</span>
                <span style={{ color: "#FAD29E" }}>✓ Verified</span>
              </div>
            </div>
          </div>
        </div>

        {/* 6-Item Hairline FAQ Accordion */}
        <div id="faq" className="wk-faq-wrap">
          <div style={{ textAlign: "center" }}>
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              Engineering &amp; Safety FAQ
            </span>
            <h2 className="wk-section-title" style={{ marginTop: 12 }}>
              Guardrails, privacy, and <em>local execution.</em>
            </h2>
          </div>

          <div className="wk-faq-list">
            {FAQ_ITEMS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div key={item.q} className={`wk-faq-item ${isOpen ? "is-open" : ""}`}>
                  <button
                    type="button"
                    className="wk-faq-trigger"
                    aria-expanded={isOpen}
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                  >
                    <span>{item.q}</span>
                    <span className="wk-faq-icon" aria-hidden="true">
                      +
                    </span>
                  </button>
                  <div className="wk-faq-panel">
                    <div className="wk-faq-panel-inner">
                      <p className="wk-faq-answer">{item.a}</p>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
};
