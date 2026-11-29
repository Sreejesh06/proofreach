import React, { useEffect, useState } from "react";
import {
  loadStudioBootstrap,
  resolveAuthorName,
  resolveRepoSlug,
} from "./lib/studioApi";
import { MotionProvider, useMotion } from "./motion/MotionContext";
import { ScrollProgressBar, WarmCursor } from "./motion/primitives";
import { Navbar } from "./components/Navbar";
import { SpotlightPalette } from "./components/SpotlightPalette";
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
}> = ({ selectedDomain, onSelectDomain, repoSlug, liveStudio }) => {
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
      <DraftAnatomyReel />
      <FaqSection />
    </main>
  );
};

export const App: React.FC = () => {
  const [repoSlug, setRepoSlug] = useState<string>(() => resolveRepoSlug());
  const [authorName, setAuthorName] = useState<string>(() => resolveAuthorName());
  const [liveStudio, setLiveStudio] = useState<boolean>(false);
  const [selectedDomain, setSelectedDomain] = useState<string>("turso.tech");
  const [paletteOpen, setPaletteOpen] = useState<boolean>(false);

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
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <MotionProvider>
      <ScrollProgressBar />
      <WarmCursor />
      <Navbar onOpenPalette={() => setPaletteOpen(true)} repoSlug={repoSlug} />

      <SpotlightPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSelectTargetDomain={setSelectedDomain}
        repoSlug={repoSlug}
      />

      <ShowcaseMain
        selectedDomain={selectedDomain}
        onSelectDomain={setSelectedDomain}
        repoSlug={repoSlug}
        liveStudio={liveStudio}
      />

      <WarmFooter repoSlug={repoSlug} authorName={authorName} />
    </MotionProvider>
  );
};
