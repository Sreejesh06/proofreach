import React, { useEffect, useState } from "react";
import {
  loadStudioBootstrap,
  resolveAuthorName,
  resolveRepoSlug,
} from "./lib/studioApi";
import { MotionProvider, useMotion } from "./motion/MotionContext";
import { ScrollProgressBar } from "./motion/primitives";
import { Navbar } from "./components/Navbar";
import { WarmKnockWorkbench, WorkbenchTab } from "./components/WarmKnockWorkbench";
import { HeroScene } from "./components/HeroScene";
import { WhyWarmKnockStory } from "./components/WhyWarmKnockStory";
import { LiveShowcaseTrack } from "./components/LiveShowcaseTrack";
import { MonumentalZoomCurtain } from "./components/MonumentalZoomCurtain";
import { ArchitectureStaircase } from "./components/ArchitectureStaircase";
import { DraftAnatomyReel } from "./components/DraftAnatomyReel";
import { FaqSection } from "./components/FaqSection";
import { WarmFooter } from "./components/WarmFooter";

const ShowcaseMain: React.FC<{
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  repoSlug: string;
  liveStudio: boolean;
  onOpenDraftCheck: () => void;
}> = ({ selectedDomain, onSelectDomain, repoSlug, liveStudio, onOpenDraftCheck }) => {
  const { scrollToTarget } = useMotion();

  return (
    <main id="top">
      <HeroScene
        selectedDomain={selectedDomain}
        onSelectDomain={onSelectDomain}
        onInspectBrief={() => scrollToTarget("#showcase")}
        repoSlug={repoSlug}
      />
      <WhyWarmKnockStory />
      <LiveShowcaseTrack
        selectedDomain={selectedDomain}
        onSelectDomain={onSelectDomain}
        repoSlug={repoSlug}
        liveStudio={liveStudio}
      />
      <MonumentalZoomCurtain />
      <ArchitectureStaircase />
      <DraftAnatomyReel onOpenDraftCheck={onOpenDraftCheck} />
      <FaqSection />
    </main>
  );
};

export const App: React.FC = () => {
  const [repoSlug, setRepoSlug] = useState<string>(() => resolveRepoSlug());
  const [authorName, setAuthorName] = useState<string>(() => resolveAuthorName());
  const [liveStudio, setLiveStudio] = useState<boolean>(false);
  const [selectedDomain, setSelectedDomain] = useState<string>("turso.tech");
  const [workbenchOpen, setWorkbenchOpen] = useState<boolean>(false);
  const [workbenchTab, setWorkbenchTab] = useState<WorkbenchTab>("lint");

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
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setWorkbenchTab("lint");
        setWorkbenchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const openWorkbench = (tab: WorkbenchTab = "lint") => {
    setWorkbenchTab(tab);
    setWorkbenchOpen(true);
  };

  return (
    <MotionProvider>
      <ScrollProgressBar />
      <Navbar onOpenWorkbench={() => openWorkbench("lint")} repoSlug={repoSlug} />

      <WarmKnockWorkbench
        open={workbenchOpen}
        initialTab={workbenchTab}
        onClose={() => setWorkbenchOpen(false)}
        repoSlug={repoSlug}
      />

      <ShowcaseMain
        selectedDomain={selectedDomain}
        onSelectDomain={setSelectedDomain}
        repoSlug={repoSlug}
        liveStudio={liveStudio}
        onOpenDraftCheck={() => openWorkbench("lint")}
      />

      <WarmFooter repoSlug={repoSlug} authorName={authorName} />
    </MotionProvider>
  );
};
