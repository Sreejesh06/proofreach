import { LintReport, runClientProseLint } from "./clientLint";

export type StudioView = "overview" | "triage" | "pipeline" | "lint";
export type PdfThemeId = "stripe_rfc" | "linear_minimal" | "academic_systems" | "arch_matrix";

export interface CompanyRecord {
  domain: string;
  company_name: string;
  founder_name: string;
  to_email: string;
  status: string;
  stage: string;
  mode: string;
  theme: PdfThemeId;
  note: string;
  subject: string;
  body: string;
  gh_signals: number;
  has_hn: boolean;
  word_count: number;
  updated_at: string;
  top_signal: string;
  send_window: string;
  compose_url: string;
  logo?: string;
}

export interface WarmKnockBootPayload {
  csrfToken?: string;
  repoSlug?: string;
  authorName?: string;
  liveStudio?: boolean;
  draftsToday?: number;
  maxDaily?: number;
  voiceLabel?: string;
  eduWarning?: string;
  initialView?: StudioView;
  companies?: CompanyRecord[];
}

declare global {
  interface Window {
    __WARMKNOCK_BOOT__?: WarmKnockBootPayload;
  }
}

export const PIPELINE_STAGES = [
  { id: "drafted", label: "Drafted" },
  { id: "sent", label: "Sent" },
  { id: "replied", label: "Replied" },
  { id: "interview", label: "Interview" },
  { id: "offer", label: "Offer" },
] as const;

export const PDF_THEMES: { id: PdfThemeId; label: string; subtitle: string }[] = [
  { id: "stripe_rfc", label: "Stripe RFC", subtitle: "2-column trade-offs & rollout plan" },
  { id: "linear_minimal", label: "Linear Minimal", subtitle: "High-density product & latency brief" },
  { id: "academic_systems", label: "Academic Systems", subtitle: "Flamegraph & benchmark methodology" },
  { id: "arch_matrix", label: "Arch Matrix", subtitle: "Failure modes & concurrency table" },
];

export function buildGmailComposeUrl(to: string, subject: string, body: string): string {
  const params = new URLSearchParams({
    view: "cm",
    fs: "1",
    to: to.trim(),
    su: subject.trim(),
    body,
  });
  return `https://mail.google.com/mail/?${params.toString()}`;
}

const RAW_DEMO_COMPANIES: CompanyRecord[] = [
  {
    domain: "turso.tech",
    company_name: "Turso",
    founder_name: "Glauber Costa",
    to_email: "glauber@turso.tech",
    status: "drafted",
    stage: "replied",
    mode: "internship",
    theme: "linear_minimal",
    note: "Benchmarked libSQL embedded replica WAL batching over 120ms RTT.",
    subject: "Turso WAL frame batching on high-RTT links",
    body: [
      "Hi Glauber,",
      "",
      "Benchmarked libSQL embedded replica sync from Bengaluru to us-east today and noticed frame acknowledgements serialize every 64 pages over 120ms RTT links. Built a small Rust WAL shipping prototype that pipelines 4 batches in flight and cuts cold sync time from 1.9s to 610ms.",
      "",
      "Put together a 1-page Typst note with the flamegraph and benchmark script for a systems intern role. Open to a 15-min call next week?",
      "",
      "Alex",
    ].join("\n"),
    gh_signals: 5,
    has_hn: true,
    word_count: 76,
    updated_at: "2026-11-29",
    top_signal: "libsql#819 · 0 open PRs · embedded replica WAL batching over 120ms RTT",
    send_window: "Thu 9:00 AM EST",
    compose_url: "",
    logo: "./logos/turso.svg",
  },
  {
    domain: "linear.app",
    company_name: "Linear",
    founder_name: "Tuomas Artman",
    to_email: "tuomas@linear.app",
    status: "drafted",
    stage: "interview",
    mode: "internship",
    theme: "stripe_rfc",
    note: "Profiled IndexedDB delta compaction during 40k-issue offline workspace hydration.",
    subject: "Linear IndexedDB delta compaction during cold tab wake",
    body: [
      "Hi Tuomas,",
      "",
      "Profiled sync hydration on a 40k-issue workspace after a 72-hour offline tab sleep and saw IDB cursor reads block main-thread input for 140ms when tombstones cluster. Tested a chunked Web Worker merge pass in TypeScript that keeps frame times under 7ms.",
      "",
      "Sketched a 1-page note on how chunked compaction fits your client sync engine for a summer client-infra role. Free for a 15-min chat next week?",
      "",
      "Alex",
    ].join("\n"),
    gh_signals: 4,
    has_hn: true,
    word_count: 74,
    updated_at: "2026-11-28",
    top_signal: "linear-sdk#312 · 0 open PRs · offline delta cursor coalescing",
    send_window: "Tue 8:45 AM PST",
    compose_url: "",
    logo: "./logos/linear.svg",
  },
  {
    domain: "posthog.com",
    company_name: "PostHog",
    founder_name: "James Hawkins",
    to_email: "james@posthog.com",
    status: "drafted",
    stage: "sent",
    mode: "oss-first-pr",
    theme: "academic_systems",
    note: "Reproduced ClickHouse session-replay chunk flush spike on bursty ingestion.",
    subject: "PostHog rrweb batch flusher memory cap (issue 24108)",
    body: [
      "Hi James,",
      "",
      "Reproduced issue 24108 locally where bursty rrweb mutation snapshots queue unbounded buffers before the 2.5s flush tick. Capped per-session byte watermarks in my local worker branch and trimmed peak RSS by 38% on 500-tab replay traces.",
      "",
      "Attached a 1-page benchmark note alongside the test case. Would value quick feedback from the ingestion team next week.",
      "",
      "Alex",
    ].join("\n"),
    gh_signals: 6,
    has_hn: true,
    word_count: 63,
    updated_at: "2026-11-27",
    top_signal: "posthog#24108 · 0 open PRs · rrweb ingestion buffer watermark",
    send_window: "Wed 9:30 AM GMT",
    compose_url: "",
    logo: "./logos/posthog.svg",
  },
  {
    domain: "raycast.com",
    company_name: "Raycast",
    founder_name: "Thomas Paul Mann",
    to_email: "thomas@raycast.com",
    status: "drafted",
    stage: "drafted",
    mode: "freelance-audit",
    theme: "arch_matrix",
    note: "Measured Node worker RPC cold-start overhead across 18 heavy TypeScript extensions.",
    subject: "Raycast extension worker V8 snapshot warm-up note",
    body: [
      "Hi Thomas,",
      "",
      "Traced extension host cold launch across 18 store extensions with large React trees and measured 95ms spent re-parsing shared reconciler bundles on initial keystroke. Pre-warming a shared read-only V8 bytecode cache cut first-paint latency down to 28ms.",
      "",
      "Wrote a 1-page architecture brief scoping a weekend audit on extension host startup. Happy to send the PDF over if useful?",
      "",
      "Alex",
    ].join("\n"),
    gh_signals: 3,
    has_hn: false,
    word_count: 66,
    updated_at: "2026-11-26",
    top_signal: "extensions#14902 · 0 open PRs · extension worker cold-launch parse budget",
    send_window: "Thu 9:15 AM GMT",
    compose_url: "",
    logo: "./logos/raycast.svg",
  },
];

export const DEMO_COMPANIES: CompanyRecord[] = RAW_DEMO_COMPANIES.map((c) => ({
  ...c,
  compose_url: buildGmailComposeUrl(c.to_email, c.subject, c.body),
}));

export function resolveRepoSlug(): string {
  if (typeof window !== "undefined" && window.__WARMKNOCK_BOOT__?.repoSlug) {
    return window.__WARMKNOCK_BOOT__.repoSlug;
  }
  if (typeof document !== "undefined") {
    const meta = document.querySelector('meta[name="wk-repo"]')?.getAttribute("content")?.trim();
    if (meta) return meta;
  }
  return "warmknock/warmknock";
}

export function resolveAuthorName(): string {
  if (typeof window !== "undefined" && window.__WARMKNOCK_BOOT__?.authorName) {
    return window.__WARMKNOCK_BOOT__.authorName;
  }
  if (typeof document !== "undefined") {
    const meta = document.querySelector('meta[name="wk-author"]')?.getAttribute("content")?.trim();
    if (meta) return meta;
  }
  return "WarmKnock Contributors";
}

function isLocalhostStudio(): boolean {
  if (typeof window === "undefined") return false;
  if (window.__WARMKNOCK_BOOT__?.liveStudio) return true;
  const { hostname, protocol } = window.location;
  return (
    (protocol === "http:" || protocol === "https:") &&
    (hostname === "127.0.0.1" || hostname === "localhost") &&
    Boolean(window.__WARMKNOCK_BOOT__?.csrfToken)
  );
}

export interface StudioBootstrapState {
  liveStudio: boolean;
  csrfToken: string;
  repoSlug: string;
  authorName: string;
  draftsToday: number;
  maxDaily: number;
  voiceLabel: string;
  eduWarning: string;
  initialView: StudioView;
  companies: CompanyRecord[];
}

export async function loadStudioBootstrap(): Promise<StudioBootstrapState> {
  const boot = typeof window !== "undefined" ? window.__WARMKNOCK_BOOT__ : undefined;
  const repoSlug = resolveRepoSlug();
  const authorName = resolveAuthorName();

  let urlView: StudioView | undefined;
  if (typeof window !== "undefined") {
    const params = new URLSearchParams(window.location.search);
    const v = params.get("view")?.toLowerCase();
    if (v === "overview" || v === "triage" || v === "pipeline" || v === "lint") {
      urlView = v;
    }
  }

  const base: StudioBootstrapState = {
    liveStudio: Boolean(boot?.liveStudio && boot?.csrfToken),
    csrfToken: boot?.csrfToken || "",
    repoSlug,
    authorName,
    draftsToday: boot?.draftsToday ?? 4,
    maxDaily: boot?.maxDaily ?? 15,
    voiceLabel: boot?.voiceLabel || "natural",
    eduWarning: boot?.eduWarning || "",
    initialView: urlView || boot?.initialView || "overview",
    companies: boot?.companies?.length ? boot.companies : DEMO_COMPANIES,
  };

  if (isLocalhostStudio()) {
    try {
      const res = await fetch("./api/companies", { credentials: "same-origin" });
      if (res.ok) {
        const data = (await res.json()) as { companies?: CompanyRecord[] };
        if (Array.isArray(data.companies) && data.companies.length > 0) {
          base.companies = data.companies;
          base.liveStudio = true;
        }
      }
    } catch {
      // Static preview fallback with zero console noise
    }
  }

  return base;
}

async function postStudioJson<T>(
  path: string,
  csrfToken: string,
  payload: Record<string, unknown>
): Promise<T | null> {
  if (!csrfToken) return null;
  try {
    const res = await fetch(path, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken,
      },
      body: JSON.stringify({ ...payload, csrf_token: csrfToken }),
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

export async function saveCompanyDraft(
  csrfToken: string,
  record: Pick<CompanyRecord, "domain" | "to_email" | "subject" | "body" | "note" | "theme">
): Promise<{ savedRemote: boolean; compose_url: string }> {
  const fallbackUrl = buildGmailComposeUrl(record.to_email, record.subject, record.body);
  const res = await postStudioJson<{ compose_url?: string }>("./api/draft/update", csrfToken, record);
  return {
    savedRemote: Boolean(res),
    compose_url: res?.compose_url || fallbackUrl,
  };
}

export async function updateCompanyStage(
  csrfToken: string,
  domain: string,
  stage: string
): Promise<boolean> {
  const res = await postStudioJson<{ status: string }>("./api/stage/update", csrfToken, {
    domain,
    stage,
  });
  return Boolean(res);
}

export async function lintDraftText(
  csrfToken: string,
  text: string,
  context: "auto" | "short" | "document" = "auto"
): Promise<LintReport> {
  if (csrfToken) {
    const remote = await postStudioJson<LintReport>("./api/lint", csrfToken, { text, context });
    if (remote && Array.isArray(remote.issues)) {
      return remote;
    }
  }
  return runClientProseLint(text, context);
}
