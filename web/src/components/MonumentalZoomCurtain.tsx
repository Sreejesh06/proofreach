import React, { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

export const MonumentalZoomCurtain: React.FC = () => {
  const trackRef = useRef<HTMLElement | null>(null);
  const preLineRef = useRef<HTMLDivElement | null>(null);
  const zoomLockupRef = useRef<HTMLDivElement | null>(null);
  const curtainRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const track = trackRef.current;
    const preLine = preLineRef.current;
    const zoomLockup = zoomLockupRef.current;
    const curtain = curtainRef.current;
    if (!track || !preLine || !zoomLockup || !curtain || reducedMotion || freezeSeconds !== null) {
      return;
    }

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia();

      mm.add(
        {
          isDesktop: "(min-width: 900px)",
          isMobile: "(max-width: 899px)",
        },
        (context) => {
          const { isDesktop } = context.conditions as { isDesktop: boolean };
          const targetScale = isDesktop ? 2.72 : 1.95;

          gsap.set(curtain, { scaleX: 0, transformOrigin: "50% 50%" });
          gsap.set(zoomLockup, { scale: 1, transformOrigin: "50% 50%" });

          const tl = gsap.timeline({
            scrollTrigger: {
              trigger: track,
              start: "top top",
              end: "bottom bottom",
              scrub: 0.4,
              refreshPriority: 20,
              invalidateOnRefresh: true,
            },
          });

          // Phase 1 (0.00 -> 0.56): Kicker lifts out while "Give a WarmKnock." + Ember zoom 1x -> 2.72x
          tl.fromTo(
            preLine,
            { y: 0, autoAlpha: 1 },
            { y: -84, autoAlpha: 0, duration: 0.36, ease: "power2.in" },
            0
          ).fromTo(
            zoomLockup,
            { scale: 1 },
            { scale: targetScale, duration: 0.56, ease: "power1.inOut" },
            0
          );

          // Phase 2 (0.54 -> 0.96): Center-out warm oat-linen (#FAF6F0) curtain wipes scaleX(0 -> 1)
          tl.fromTo(
            curtain,
            { scaleX: 0 },
            { scaleX: 1, duration: 0.42, ease: "power2.inOut" },
            0.54
          );

          // Hold solid scaleX(1) 0.96 -> 1.00 for seamless transition into #architecture
          tl.to(curtain, { scaleX: 1, duration: 0.04, ease: "none" }, 0.96);
        }
      );
    }, trackRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  return (
    <section
      id="transition"
      ref={trackRef}
      className="wk-curtain-track"
      aria-label="Give a WarmKnock editorial transition"
    >
      <div className="wk-curtain-stage">
        <div className="wk-curtain-ambient" aria-hidden="true" />

        <div className="wk-curtain-center">
          <div ref={preLineRef} className="wk-zoom-preline">
            Stop spraying resumes.
          </div>

          <div ref={zoomLockupRef} className="wk-zoom-lockup" data-zoom-lockup>
            <span className="wk-mascot-glow">
              <picture>
                <source srcSet="./mascot/mascot-knock.webp" type="image/webp" />
                <img
                  src="./mascot/mascot-knock.png"
                  alt="Ember WarmKnock mascot"
                  width={152}
                  height={152}
                  loading="lazy"
                  decoding="async"
                  className="wk-zoom-mascot"
                />
              </picture>
            </span>
            <h2 className="wk-zoom-headline">
              Give a <em>WarmKnock.</em>
            </h2>
          </div>
        </div>

        {/* Compositor-only center-out sunlit oat-linen curtain */}
        <div ref={curtainRef} className="wk-warm-curtain" data-warm-curtain aria-hidden="true" />
      </div>
    </section>
  );
};
