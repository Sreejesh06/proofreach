import React, { useEffect, useState } from "react";
import {
  CompanyRecord,
  DEMO_COMPANIES,
  loadStudioBootstrap,
  resolveAuthorName,
  resolveRepoSlug,
  StudioView,
} from "./lib/studioApi";
import { MotionProvider, useMotion } from "./motion/MotionContext";
import { WarmCursor } from "./motion/primitives";
import { Navbar } from "./components/Navbar";
import { SpotlightPalette } from "./components/SpotlightPalette";
import { HeroScene } from "./components/HeroScene";
import { LiveMotionTheater } from "./components/LiveMotionTheater";
import { WhyWarmKnockStory } from "./components/WhyWarmKnockStory";
import { HowItWorksBento } from "./components/HowItWorksBento";
import { DraftAnatomyReel } from "./components/DraftAnatomyReel";
import { PlaybookShowcaseAndFaq } from "./components/PlaybookShowcaseAndFaq";
import { StudioWorkspace } from "./components/StudioWorkspace";
import { WarmFooter } from "./components/WarmFooter";

const OverviewMain: React.FC<{
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  onSelectView: (view: StudioView) => void;
  repoSlug: string;
}> = ({ selectedDomain, onSelectDomain, onSelectView, repoSlug }) => {
  const { scrollToTarget } = useMotion();

  return (
    <main>
      <HeroScene
        selectedDomain={selectedDomain}
        onSelectDomain={onSelectDomain}
        onWatchBrief={() => scrollToTarget("#live-brief")}
        onOpenStudioView={onSelectView}
      />
      <LiveMotionTheater selectedDomain={selectedDomain} repoSlug={repoSlug} />
      <WhyWarmKnockStory />
      <HowItWorksBento />
      <DraftAnatomyReel />
      <PlaybookShowcaseAndFaq />
    </main>
  );
};

export const App: React.FC = () => {
  const [activeView, setActiveView] = useState<StudioView>(() => {
    if (typeof window === "undefined") return "overview";
    const v = new URLSearchParams(window.location.search).get("view")?.toLowerCase();
    if (v === "triage" || v === "pipeline" || v === "lint") return v;
    return window.__WARMKNOCK_BOOT__?.initialView || "overview";
  });

  const [repoSlug, setRepoSlug] = useState<string>(() => resolveRepoSlug());
  const [authorName, setAuthorName] = useState<string>(() => resolveAuthorName());
  const [liveStudio, setLiveStudio] = useState<boolean>(false);
  const [csrfToken, setCsrfToken] = useState<string>("");
  const [draftsToday, setDraftsToday] = useState<number>(4);
  const [maxDaily, setMaxDaily] = useState<number>(15);
  const [eduWarning, setEduWarning] = useState<string>("");
  const [companies, setCompanies] = useState<CompanyRecord[]>(DEMO_COMPANIES);
  const [selectedDomain, setSelectedDomain] = useState<string>("turso.tech");
  const [paletteOpen, setPaletteOpen] = useState<boolean>(false);

  useEffect(() => {
    loadStudioBootstrap().then((boot) => {
      setRepoSlug(boot.repoSlug);
      setAuthorName(boot.authorName);
      setLiveStudio(boot.liveStudio);
      setCsrfToken(boot.csrfToken);
      setDraftsToday(boot.draftsToday);
      setMaxDaily(boot.maxDaily);
      setEduWarning(boot.eduWarning);
      setCompanies(boot.companies);
    });
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleSelectView = (next: StudioView) => {
    setActiveView(next);
    if (typeof window !== "undefined" && window.location.protocol !== "file:") {
      const url = new URL(window.location.href);
      if (next === "overview") {
        url.searchParams.delete("view");
      } else {
        url.searchParams.set("view", next);
      }
      window.history.replaceState({}, "", url.toString());
    }
  };

  return (
    <MotionProvider activeKey={activeView}>
      <WarmCursor />
      <Navbar
        activeView={activeView}
        onSelectView={handleSelectView}
        onOpenPalette={() => setPaletteOpen(true)}
        repoSlug={repoSlug}
        draftsToday={draftsToday}
        maxDaily={maxDaily}
      />

      <SpotlightPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSelectView={handleSelectView}
        onSelectTargetDomain={setSelectedDomain}
        repoSlug={repoSlug}
      />

      {activeView === "overview" ? (
        <OverviewMain
          selectedDomain={selectedDomain}
          onSelectDomain={setSelectedDomain}
          onSelectView={handleSelectView}
          repoSlug={repoSlug}
        />
      ) : (
        <StudioWorkspace
          activeView={activeView}
          liveStudio={liveStudio}
          csrfToken={csrfToken}
          companies={companies}
          onUpdateCompanies={setCompanies}
          onSwitchView={handleSelectView}
          eduWarning={eduWarning}
        />
      )}

      <WarmFooter repoSlug={repoSlug} authorName={authorName} onSelectView={handleSelectView} />
    </MotionProvider>
  );
};
