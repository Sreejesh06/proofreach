import React, { useState } from "react";
import { SplitHeadline, SplitLine } from "../motion/primitives";

const FAQ_ITEMS = [
  {
    q: "Does WarmKnock ever send emails automatically in the background?",
    a: "Never. WarmKnock only creates drafts via Gmail's draft endpoint or opens a pre-filled compose tab. Zero background send loops, sequence schedulers, or bulk blast commands exist in the repository.",
  },
  {
    q: "Why does it cost $0 in extra API keys?",
    a: "When installed as an agent skill or MCP server inside Claude Code, Cursor, Codex, or Gemini CLI, your existing coding agent performs the reasoning while WarmKnock handles safe public fetching, SQLite deduplication, prose checks, and local Typst PDF rendering.",
  },
  {
    q: "How fast is the 1-page PDF compiler, and does it phone home?",
    a: "WarmKnock compiles Typst templates locally in roughly 70 to 90 milliseconds without launching a headless browser or calling any external rendering API. Offline SIL Open Font License fonts ship inside the package.",
  },
  {
    q: "How does WarmKnock prevent prompt injection or SSRF from untrusted startup pages?",
    a: "Every public web fetch resolves DNS first and blocks loopback, link-local, cloud metadata, and private IP ranges, disables unsafe redirects, enforces strict byte caps, and wraps scraped snippets inside untrusted data fences.",
  },
  {
    q: "What does the linear-time prose checker inspect?",
    a: "It runs in O(N) linear time across 19 named patterns including filler words, throat-clearing openers, binary contrasts, dramatic colon reveals, mid-sentence bolding clutter, and em-dash overuse, returning specific line fixes without rewriting your voice.",
  },
  {
    q: "How does the OSS First PR playbook respect open-source maintainers?",
    a: "It caps word count tightly, requires a real pull request URL that you tested locally by hand, and appends an honest disclosure line noting that WarmKnock organized repo signals while code and tests were verified manually.",
  },
];

export const FaqSection: React.FC = () => {
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  return (
    <section id="faq" className="wk-faq-section" aria-label="Engineering and safety FAQ">
      <div className="wk-container">
        <div className="wk-faq-wrap">
          <div style={{ textAlign: "center" }}>
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              Engineering &amp; Safety FAQ
            </span>
            <SplitHeadline
              as="h2"
              refreshPriority={0}
              className="wk-section-title"
              ariaLabel="Guardrails, privacy, and local execution."
            >
              <SplitLine>
                Guardrails, privacy, and <em>local execution.</em>
              </SplitLine>
            </SplitHeadline>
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
