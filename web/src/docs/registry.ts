import type { ComponentType } from "react";
import MiniSearch from "minisearch";

import IntroductionMdx from "./pages/introduction.mdx";
import InstallationMdx from "./pages/installation.mdx";
import QuickstartMdx from "./pages/quickstart.mdx";
import McpServerMdx from "./pages/mcp-server.mdx";
import PlaybooksMdx from "./pages/playbooks.mdx";
import CallPrepAndCrmMdx from "./pages/call-prep-and-crm.mdx";
import TypstBriefsMdx from "./pages/typst-briefs.mdx";
import ProseLinterAndSafetyMdx from "./pages/prose-linter-and-safety.mdx";
import CliReferenceMdx from "./pages/cli-reference.mdx";
import ConfigurationMdx from "./pages/configuration.mdx";

export type DocGroupName = "Getting Started" | "Guides" | "Core Concepts" | "Reference";

export interface TocHeading {
  id: string;
  label: string;
  level: 2 | 3;
}

export interface DocChapter {
  slug: string;
  group: DocGroupName;
  title: string;
  shortTitle: string;
  eyebrow: string;
  description: string;
  readTime: string;
  Component: ComponentType<{ components?: Record<string, ComponentType<any>> }>;
  toc: TocHeading[];
  searchKeywords: string;
}

export const SLUG_ALIASES: Record<string, string> = {
  overview: "introduction",
  "mcp-agents": "mcp-server",
  troubleshooting: "configuration",
};

export function resolveChapterSlug(raw: string): string {
  const cleaned = raw.trim().toLowerCase();
  const mapped = SLUG_ALIASES[cleaned] || cleaned;
  return DOC_CHAPTERS.some((c) => c.slug === mapped) ? mapped : DOC_CHAPTERS[0].slug;
}

export const DOC_CHAPTERS: DocChapter[] = [
  {
    slug: "introduction",
    group: "Getting Started",
    title: "Introduction",
    shortTitle: "Introduction",
    eyebrow: "Getting Started",
    description:
      "What WarmKnock does, how the four-stage local pipeline operates, safety guarantees, and which credentials each workflow requires.",
    readTime: "3 min read",
    Component: IntroductionMdx,
    toc: [
      { id: "choose-your-workflow", label: "Choose your workflow", level: 2 },
      { id: "how-warmknock-works", label: "How WarmKnock works", level: 2 },
      { id: "safety-guarantees", label: "Safety guarantees", level: 2 },
      { id: "credential-requirements-by-workflow", label: "Credential requirements", level: 2 },
    ],
    searchKeywords:
      "overview architecture local-first draft-only gmail research vs target credentials oauth gemini_api_key sqlite",
  },
  {
    slug: "installation",
    group: "Getting Started",
    title: "Installation",
    shortTitle: "Installation",
    eyebrow: "Getting Started",
    description:
      "Install WarmKnock on macOS, Linux, or Windows using uv, uvx, npx, pipx, or from source.",
    readTime: "3 min read",
    Component: InstallationMdx,
    toc: [
      { id: "system-requirements", label: "System requirements", level: 2 },
      { id: "install-with-uv-recommended", label: "Install with uv", level: 2 },
      { id: "run-with-npx-or-pipx", label: "Run with npx or pipx", level: 2 },
      { id: "install-from-source", label: "Install from source", level: 2 },
      { id: "verify-the-installation", label: "Verify the installation", level: 2 },
      { id: "upgrade-and-uninstall", label: "Upgrade & uninstall", level: 2 },
    ],
    searchKeywords:
      "install setup uv uvx uv tool install npx pipx python 3.11 update-shell upgrade uninstall windows macos linux",
  },
  {
    slug: "quickstart",
    group: "Getting Started",
    title: "Quickstart",
    shortTitle: "Quickstart",
    eyebrow: "Getting Started · Tutorial",
    description:
      "Create a verified profile from your resume and GitHub handle, scan a startup repo for unclaimed issues, compile a 1-page PDF brief, and stage a Gmail draft in 5 minutes.",
    readTime: "5 min read",
    Component: QuickstartMdx,
    toc: [
      { id: "before-you-begin", label: "Before you begin", level: 2 },
      { id: "step-1-create-your-verified-profile", label: "1. Create verified profile", level: 2 },
      { id: "step-2-configure-your-api-key-and-run-doctor", label: "2. API key & doctor", level: 2 },
      { id: "step-3-scan-for-unclaimed-0-pr-issues", label: "3. Scan 0-PR issues", level: 2 },
      { id: "step-4-compile-your-1-page-brief-and-email-draft", label: "4. Compile brief & draft", level: 2 },
      { id: "step-5-review-in-studio-and-send-from-gmail", label: "5. Review in Studio", level: 2 },
    ],
    searchKeywords:
      "tutorial first 5 minutes warmknock init cv.pdf doctor tiny-fix research studio 127.0.0.1:7842 .edu .ac.in PATCH_BRIEF.md",
  },
  {
    slug: "mcp-server",
    group: "Guides",
    title: "Use with Coding Agents (MCP)",
    shortTitle: "Coding Agents (MCP)",
    eyebrow: "Guides · Integration",
    description:
      "Connect warmknock-mcp to Claude Code, Claude Desktop, Cursor, VS Code, Windsurf, or Antigravity over stdio with zero external LLM API keys.",
    readTime: "5 min read",
    Component: McpServerMdx,
    toc: [
      { id: "how-zero-key-mcp-mode-works", label: "How zero-key MCP works", level: 2 },
      { id: "before-you-begin", label: "Before you begin", level: 2 },
      { id: "step-1-install-the-agent-skill", label: "1. Install agent skill", level: 2 },
      { id: "step-2-configure-your-mcp-client", label: "2. Configure MCP client", level: 2 },
      { id: "step-3-run-an-outreach-workflow-from-chat", label: "3. Run from chat", level: 2 },
      { id: "mcp-tool-reference", label: "MCP tool reference", level: 2 },
    ],
    searchKeywords:
      "warmknock-mcp mcpServers servers vscode cursor claude code desktop antigravity npx skills add discover_startups inspect_company_signals find_tiny_fixes generate_teardown_pdf lint_draft draft_outreach_email sync_crm",
  },
  {
    slug: "playbooks",
    group: "Guides",
    title: "Outreach Playbooks",
    shortTitle: "Outreach Playbooks",
    eyebrow: "Guides · Workflows",
    description:
      "Configure --mode for startup engineering roles, fixed-scope technical audits, upstream open-source pull requests, and student hackathons.",
    readTime: "6 min read",
    Component: PlaybooksMdx,
    toc: [
      { id: "compare-outreach-modes", label: "Compare outreach modes", level: 2 },
      { id: "pitch-startup-engineering-and-internship-roles", label: "Engineering & internships", level: 2 },
      { id: "propose-a-fixed-scope-technical-audit", label: "Fixed-scope audits", level: 2 },
      { id: "share-context-on-an-upstream-pull-request", label: "Upstream OSS pull requests", level: 2 },
      { id: "pitch-a-hackathon-prize-track-or-workshop", label: "Hackathon sponsorships", level: 2 },
    ],
    searchKeywords:
      "--mode internship freelance-audit oss-first-pr hackathon-sponsor --pr-url exit code 2 disclosure consultant maintainer",
  },
  {
    slug: "call-prep-and-crm",
    group: "Guides",
    title: "Prepare for Calls & Track Replies",
    shortTitle: "Call Prep & CRM",
    eyebrow: "Guides · Pipeline",
    description:
      "Generate 15-minute founder call battlecards with commit deltas since send, update stages, draft one follow-up, and sync to CSV, Google Sheets, or Streak.",
    readTime: "5 min read",
    Component: CallPrepAndCrmMdx,
    toc: [
      { id: "generate-a-15-minute-call-battlecard", label: "15-min call battlecard", level: 2 },
      { id: "update-pipeline-stages", label: "Update pipeline stages", level: 2 },
      { id: "queue-batches-and-draft-follow-ups", label: "Batches & follow-ups", level: 2 },
      { id: "export-to-csv-google-sheets-or-streak-crm", label: "CSV, Sheets & Streak CRM", level: 2 },
    ],
    searchKeywords:
      "warmknock prep battlecard call sheet status mark track followups add-target run export csv sync-sheet sync-streak 48-hour trial PR",
  },
  {
    slug: "typst-briefs",
    group: "Core Concepts",
    title: "1-Page Typst Briefs",
    shortTitle: "1-Page Typst Briefs",
    eyebrow: "Core Concepts",
    description:
      "Anatomy of a single-page technical brief, comparison of the four --theme templates, deterministic auto selection, and compilation sandboxing.",
    readTime: "4 min read",
    Component: TypstBriefsMdx,
    toc: [
      { id: "why-a-1-page-technical-brief-works", label: "Why a 1-page brief works", level: 2 },
      { id: "anatomy-of-a-1-page-brief", label: "Anatomy of a brief", level: 2 },
      { id: "available---theme-templates", label: "Available --theme layouts", level: 2 },
      { id: "sandboxed-compilation", label: "Sandboxed compilation", level: 2 },
    ],
    searchKeywords:
      "--theme stripe_rfc linear_minimal academic_systems arch_matrix typst pdf sandbox sys_inputs --attach-pdf sha256",
  },
  {
    slug: "prose-linter-and-safety",
    group: "Core Concepts",
    title: "Prose Linter & Safety Guardrails",
    shortTitle: "Prose Linter & Safety",
    eyebrow: "Core Concepts",
    description:
      "How provenance-locked profiles, plain-text formatting, daily caps, and the 19-rule O(N) prose linter keep outreach direct and credible.",
    readTime: "5 min read",
    Component: ProseLinterAndSafetyMdx,
    toc: [
      { id: "outbound-safety-guardrails", label: "Outbound safety guardrails", level: 2 },
      { id: "how-the-19-rule-prose-linter-works", label: "19-rule prose linter", level: 2 },
      { id: "lint-drafts-and-markdown-files-from-the-cli", label: "Lint from the CLI", level: 2 },
    ],
    searchKeywords:
      "warmknock lint 19 rules banned_words binary_contrast colon_reveal em_dash_overuse provenance allowlist draft-only send window",
  },
  {
    slug: "cli-reference",
    group: "Reference",
    title: "CLI Reference",
    shortTitle: "CLI Reference",
    eyebrow: "Reference",
    description:
      "Complete syntax, flags, defaults, and exit codes for every WarmKnock command.",
    readTime: "7 min read",
    Component: CliReferenceMdx,
    toc: [
      { id: "global-options-and-exit-codes", label: "Global options & exit codes", level: 2 },
      { id: "setup-and-diagnostics", label: "Setup & diagnostics", level: 2 },
      { id: "research-and-outreach", label: "Research & outreach", level: 2 },
      { id: "tracking-call-prep-and-crm", label: "Tracking, call prep & CRM", level: 2 },
    ],
    searchKeywords:
      "cli commands flags options init doctor research tiny-fix target add-target run lint studio prep brief status mark track followups linkedin export sync-sheet sync-streak --compose-only --note --lowercase exit code 0 1 2",
  },
  {
    slug: "configuration",
    group: "Reference",
    title: "Configuration & Troubleshooting",
    shortTitle: "Configuration & FAQ",
    eyebrow: "Reference",
    description:
      "Data directory precedence ($WARMKNOCK_HOME), environment variables in .env, and step-by-step troubleshooting.",
    readTime: "5 min read",
    Component: ConfigurationMdx,
    toc: [
      { id: "data-directory-precedence", label: "Data directory precedence", level: 2 },
      { id: "environment-variables", label: "Environment variables", level: 2 },
      { id: "troubleshooting", label: "Troubleshooting", level: 2 },
    ],
    searchKeywords:
      "WARMKNOCK_HOME .env GEMINI_API_KEY ANTHROPIC_API_KEY GITHUB_TOKEN MAX_DRAFTS_PER_DAY PREFER_REGIONS HEADLESS credentials.json not found 403 rate limit spawn uvx ENOENT command not found",
  },
];

export const DOC_GROUPS: DocGroupName[] = [
  "Getting Started",
  "Guides",
  "Core Concepts",
  "Reference",
];

export interface SearchEntry {
  id: string;
  slug: string;
  hash?: string;
  chapterTitle: string;
  group: string;
  heading: string;
  snippet: string;
  keywords: string;
}

export function buildDocsSearchIndex(): {
  miniSearch: MiniSearch<SearchEntry>;
  entries: SearchEntry[];
} {
  const entries: SearchEntry[] = [];

  for (const ch of DOC_CHAPTERS) {
    entries.push({
      id: `${ch.slug}__root`,
      slug: ch.slug,
      chapterTitle: ch.title,
      group: ch.group,
      heading: ch.title,
      snippet: ch.description,
      keywords: ch.searchKeywords,
    });

    for (const h of ch.toc) {
      entries.push({
        id: `${ch.slug}__${h.id}`,
        slug: ch.slug,
        hash: h.id,
        chapterTitle: ch.title,
        group: ch.group,
        heading: h.label,
        snippet: `${ch.shortTitle} · ${ch.description}`,
        keywords: `${h.label} ${ch.searchKeywords}`,
      });
    }
  }

  const miniSearch = new MiniSearch<SearchEntry>({
    fields: ["heading", "chapterTitle", "snippet", "keywords"],
    storeFields: ["slug", "hash", "chapterTitle", "group", "heading", "snippet"],
    searchOptions: {
      boost: { heading: 3, keywords: 2, chapterTitle: 1.5 },
      fuzzy: 0.2,
      prefix: true,
    },
  });

  miniSearch.addAll(entries);
  return { miniSearch, entries };
}
