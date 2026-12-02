import React, { Suspense, lazy, useCallback, useEffect, useState } from "react";
import {
  loadStudioBootstrap,
  resolveAuthorName,
  resolveRepoSlug,
} from "./lib/studioApi";
import { MotionProvider, useMotion } from "./motion/MotionContext";
import { ScrollProgressBar } from "./motion/primitives";
import { Navbar } from "./components/Navbar";
import { HeroScene } from "./components/HeroScene";
import { WhyWarmKnockStory } from "./components/WhyWarmKnockStory";
import { BuilderGoalId, LiveShowcaseTrack } from "./components/LiveShowcaseTrack";
import { MonumentalZoomCurtain } from "./components/MonumentalZoomCurtain";
import { ArchitectureStaircase } from "./components/ArchitectureStaircase";
import { DraftAnatomyReel } from "./components/DraftAnatomyReel";
import { FaqSection } from "./components/FaqSection";
import { WarmFooter } from "./components/WarmFooter";
import "./styles/docs-portal.css";

const DocsPortal = lazy(() =>
  import("./docs/DocsPortal").then((m) => ({ default: m.DocsPortal }))
);

const HOME_TITLE = "WarmKnock · Proof-backed startup outreach without cold-blasting";

export function supportsCleanDocsPath(): boolean {
  if (typeof window === "undefined") return true;
  if (import.meta.env.DEV) return true;
  if (window.__WARMKNOCK_BOOT__?.liveStudio) return true;
  const host = window.location.hostname;
  const isLocalStatic = host === "127.0.0.1" || host === "localhost";
  return !isLocalStatic && !window.location.pathname.endsWith(".html");
}

export function detectDocsRoute(ignoreBootInitial = false): boolean {
  if (typeof window === "undefined") return false;
  if (!ignoreBootInitial && window.__WARMKNOCK_BOOT__?.initialView === "docs") {
    return true;
  }
  const p = window.location.pathname.toLowerCase();
  if (p === "/docs" || p.startsWith("/docs/") || p.endsWith("/docs.html")) {
    return true;
  }
  const params = new URLSearchParams(window.location.search);
  return params.get("view") === "docs" || Boolean(params.get("page") || params.get("doc"));
}

function buildDocsHref(slug?: string, hash?: string): string {
  if (typeof window === "undefined") return "/docs";
  const cleanSlug = slug && slug !== "introduction" && slug !== "overview" ? slug : "";
  const hashPart = hash ? `#${hash}` : "";

  if (window.location.pathname.toLowerCase().endsWith("/docs.html")) {
    const q = cleanSlug ? `?page=${encodeURIComponent(cleanSlug)}` : "";
    return `./docs.html${q}${hashPart}`;
  }

  if (supportsCleanDocsPath()) {
    const q = cleanSlug ? `?page=${encodeURIComponent(cleanSlug)}` : "";
    return `/docs${q}${hashPart}`;
  }

  const params = new URLSearchParams();
  params.set("view", "docs");
  if (cleanSlug) params.set("page", cleanSlug);
  return `${window.location.pathname}?${params.toString()}${hashPart}`;
}

function buildHomeHref(sectionHref?: string): string {
  if (typeof window === "undefined") return "/";
  const hashPart = sectionHref && sectionHref.startsWith("#") ? sectionHref : "";
  if (window.location.pathname.toLowerCase().endsWith("/docs.html")) {
    return `./index.html${hashPart}`;
  }
  if (supportsCleanDocsPath()) {
    return `/${hashPart}`;
  }
  const basePath = window.location.pathname.replace(/\/docs\/?$/i, "/") || "/";
  return `${basePath}${hashPart}`;
}

const ShowcaseMain: React.FC<{
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  selectedGoal: BuilderGoalId;
  onSelectGoal: (goal: BuilderGoalId) => void;
  onOpenDocs: () => void;
  repoSlug: string;
  liveStudio: boolean;
}> = ({
  selectedDomain,
  onSelectDomain,
  selectedGoal,
  onSelectGoal,
  onOpenDocs,
  repoSlug,
  liveStudio,
}) => {
  const { scrollToTarget } = useMotion();

  return (
    <main id="top">
      <HeroScene
        selectedDomain={selectedDomain}
        onSelectDomain={onSelectDomain}
        selectedGoal={selectedGoal}
        onSelectGoal={(goal) => {
          onSelectGoal(goal);
        }}
        onInspectBrief={() => scrollToTarget("#showcase")}
        onOpenDocs={onOpenDocs}
        repoSlug={repoSlug}
      />
      <WhyWarmKnockStory />
      <LiveShowcaseTrack
        selectedDomain={selectedDomain}
        selectedGoal={selectedGoal}
        onSelectGoal={onSelectGoal}
        repoSlug={repoSlug}
        liveStudio={liveStudio}
      />
      <MonumentalZoomCurtain />
      <ArchitectureStaircase />
      <DraftAnatomyReel />
      <FaqSection />
    </main>
  );
};

const AppShell: React.FC = () => {
  const { scrollToTarget, refreshScroll } = useMotion();
  const [activeView, setActiveView] = useState<"home" | "docs">(() =>
    detectDocsRoute(false) ? "docs" : "home"
  );
  const [repoSlug, setRepoSlug] = useState<string>(() => resolveRepoSlug());
  const [authorName, setAuthorName] = useState<string>(() => resolveAuthorName());
  const [liveStudio, setLiveStudio] = useState<boolean>(false);
  const [selectedDomain, setSelectedDomain] = useState<string>("");
  const [selectedGoal, setSelectedGoal] = useState<BuilderGoalId>("roles");

  useEffect(() => {
    loadStudioBootstrap().then((boot) => {
      setRepoSlug(boot.repoSlug);
      setAuthorName(boot.authorName);
      setLiveStudio(boot.liveStudio);
      if (boot.companies.length > 0 && boot.liveStudio) {
        setSelectedDomain(boot.companies[0].domain);
      }
    });
  }, []);

  useEffect(() => {
    const onPopState = () => {
      const nextIsDocs = detectDocsRoute(true);
      setActiveView(nextIsDocs ? "docs" : "home");
      if (!nextIsDocs) {
        document.title = HOME_TITLE;
      }
      window.requestAnimationFrame(() => {
        refreshScroll();
      });
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [refreshScroll]);

  const navigateToDocs = useCallback(
    (slug?: string, hash?: string) => {
      const nextHref = buildDocsHref(slug, hash);
      window.history.pushState({ view: "docs", page: slug || "introduction" }, "", nextHref);
      setActiveView("docs");
      window.dispatchEvent(new CustomEvent("wk:docs-route"));
      if (!hash) {
        scrollToTarget("#top", true);
      }
      window.requestAnimationFrame(() => {
        refreshScroll();
      });
    },
    [scrollToTarget, refreshScroll]
  );

  const navigateToHome = useCallback(
    (sectionHref?: string) => {
      if (activeView === "home") {
        scrollToTarget(sectionHref || "#top");
        return;
      }

      const nextHref = buildHomeHref(sectionHref);
      window.history.pushState({ view: "home" }, "", nextHref);
      document.title = HOME_TITLE;
      setActiveView("home");
      scrollToTarget("#top", true);

      window.requestAnimationFrame(() => {
        window.requestAnimationFrame(() => {
          refreshScroll();
          if (sectionHref && sectionHref !== "#top") {
            window.setTimeout(() => {
              scrollToTarget(sectionHref);
            }, 60);
          }
        });
      });
    },
    [activeView, scrollToTarget, refreshScroll]
  );

  return (
    <>
      <ScrollProgressBar />
      <Navbar
        repoSlug={repoSlug}
        activeView={activeView}
        onNavigateHome={navigateToHome}
        onNavigateDocs={() => navigateToDocs()}
      />

      {activeView === "docs" ? (
        <Suspense fallback={<div className="wkd-loading-shell" aria-busy="true" />}>
          <DocsPortal
            repoSlug={repoSlug}
            authorName={authorName}
            onNavigateHome={navigateToHome}
          />
        </Suspense>
      ) : (
        <ShowcaseMain
          selectedDomain={selectedDomain}
          onSelectDomain={setSelectedDomain}
          selectedGoal={selectedGoal}
          onSelectGoal={setSelectedGoal}
          onOpenDocs={() => navigateToDocs()}
          repoSlug={repoSlug}
          liveStudio={liveStudio}
        />
      )}

      <WarmFooter
        repoSlug={repoSlug}
        authorName={authorName}
        onNavigateHome={navigateToHome}
        onNavigateDocs={() => navigateToDocs()}
      />
    </>
  );
};

export const App: React.FC = () => (
  <MotionProvider>
    <AppShell />
  </MotionProvider>
);
