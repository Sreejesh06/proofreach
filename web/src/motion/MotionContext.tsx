import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import Lenis from "lenis";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);
gsap.defaults({ ease: "power3.out", duration: 0.85 });

interface MotionContextValue {
  reducedMotion: boolean;
  scrollToTarget: (target: string | HTMLElement, immediate?: boolean) => void;
  refreshScroll: () => void;
  freezeSeconds: number | null;
}

const MotionContext = createContext<MotionContextValue>({
  reducedMotion: false,
  scrollToTarget: () => {},
  refreshScroll: () => {},
  freezeSeconds: null,
});

export function useMotion(): MotionContextValue {
  return useContext(MotionContext);
}

interface VelocityBinding {
  el: HTMLElement;
  skewTo: gsap.QuickToFunc;
  rotTo: gsap.QuickToFunc;
  factor: number;
}

export const MotionProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const lenisRef = useRef<Lenis | null>(null);
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  });

  const [freezeSeconds] = useState<number | null>(() => {
    if (typeof window === "undefined") return null;
    const raw = new URLSearchParams(window.location.search).get("t");
    if (raw === null) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
  });

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = () => setReducedMotion(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    if (reducedMotion || freezeSeconds !== null) {
      lenisRef.current = null;
      document.documentElement.style.setProperty("--wk-velocity", "0");
      return;
    }

    const lenis = new Lenis({
      lerp: 0.095,
      smoothWheel: true,
      wheelMultiplier: 0.95,
      anchors: false,
    });
    lenisRef.current = lenis;

    let velocityTargets: VelocityBinding[] = [];
    const collectVelocityTargets = () => {
      const isFineDesktop = window.matchMedia("(pointer: fine) and (min-width: 900px)").matches;
      if (!isFineDesktop) {
        velocityTargets = [];
        return;
      }
      velocityTargets = Array.from(document.querySelectorAll<HTMLElement>("[data-velocity-item]")).map(
        (el) => ({
          el,
          skewTo: gsap.quickTo(el, "skewY", { duration: 0.36, ease: "power3.out" }),
          rotTo: gsap.quickTo(el, "rotation", { duration: 0.42, ease: "power3.out" }),
          factor: Number(el.dataset.velocityItem || 1),
        })
      );
    };

    let settleTimer: number | undefined;

    lenis.on("scroll", (e: { velocity: number }) => {
      ScrollTrigger.update();
      const v = e.velocity || 0;
      const clampedSkew = gsap.utils.clamp(-1.5, 1.5, v * 0.045);
      const clampedRot = gsap.utils.clamp(-2.5, 2.5, v * 0.065);
      document.documentElement.style.setProperty("--wk-velocity", clampedRot.toFixed(3));

      for (let i = 0; i < velocityTargets.length; i++) {
        const item = velocityTargets[i];
        item.skewTo(clampedSkew * item.factor);
        item.rotTo(clampedRot * item.factor * 0.5);
      }

      window.clearTimeout(settleTimer);
      settleTimer = window.setTimeout(() => {
        document.documentElement.style.setProperty("--wk-velocity", "0");
        for (let i = 0; i < velocityTargets.length; i++) {
          velocityTargets[i].skewTo(0);
          velocityTargets[i].rotTo(0);
        }
      }, 90);
    });

    const onTick = (time: number) => {
      lenis.raf(time * 1000);
    };
    gsap.ticker.add(onTick);
    gsap.ticker.lagSmoothing(0);

    const refreshAll = () => {
      collectVelocityTargets();
      ScrollTrigger.sort();
      ScrollTrigger.refresh();
    };

    window.addEventListener("load", refreshAll);
    if (document.fonts?.ready) {
      document.fonts.ready.then(refreshAll);
    }
    const rafId = window.requestAnimationFrame(refreshAll);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.clearTimeout(settleTimer);
      window.removeEventListener("load", refreshAll);
      gsap.ticker.remove(onTick);
      lenis.destroy();
      lenisRef.current = null;
      document.documentElement.style.setProperty("--wk-velocity", "0");
    };
  }, [reducedMotion, freezeSeconds]);

  const scrollToTarget = (target: string | HTMLElement, immediate = false) => {
    if (target === "#top") {
      if (immediate) {
        if (lenisRef.current) {
          lenisRef.current.scrollTo(0, { immediate: true });
        }
        window.scrollTo(0, 0);
        return;
      }
      if (lenisRef.current && !reducedMotion) {
        lenisRef.current.scrollTo(0, { duration: 1.0 });
      } else {
        window.scrollTo({ top: 0, behavior: reducedMotion ? "auto" : "smooth" });
      }
      return;
    }

    const rawEl = typeof target === "string" ? document.querySelector<HTMLElement>(target) : target;
    if (!rawEl) return;
    const anchorEl = (rawEl.closest(".pin-spacer") as HTMLElement | null) || rawEl;
    const navOffset = -68;
    if (lenisRef.current && !reducedMotion && !immediate) {
      lenisRef.current.scrollTo(anchorEl, { offset: navOffset, duration: 1.05 });
    } else {
      const top = anchorEl.getBoundingClientRect().top + window.scrollY + navOffset;
      window.scrollTo({ top, behavior: reducedMotion || immediate ? "auto" : "smooth" });
    }
  };

  const refreshScroll = () => {
    lenisRef.current?.resize();
    ScrollTrigger.sort();
    ScrollTrigger.refresh();
  };

  return (
    <MotionContext.Provider value={{ reducedMotion, scrollToTarget, refreshScroll, freezeSeconds }}>
      {children}
    </MotionContext.Provider>
  );
};
