import React, { useEffect, useState } from "react";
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

const ShowcaseMain: React.FC<{
  selectedDomain: string;
  onSelectDomain: (domain: string) => void;
  selectedGoal: BuilderGoalId;
  onSelectGoal: (goal: BuilderGoalId) => void;
  repoSlug: string;
  liveStudio: boolean;
}> = ({
  selectedDomain,
  onSelectDomain,
  selectedGoal,
  onSelectGoal,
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

export const App: React.FC = () => {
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

  return (
    <MotionProvider>
      <ScrollProgressBar />
      <Navbar repoSlug={repoSlug} />

      <ShowcaseMain
        selectedDomain={selectedDomain}
        onSelectDomain={setSelectedDomain}
        selectedGoal={selectedGoal}
        onSelectGoal={setSelectedGoal}
        repoSlug={repoSlug}
        liveStudio={liveStudio}
      />

      <WarmFooter repoSlug={repoSlug} authorName={authorName} />
    </MotionProvider>
  );
};
