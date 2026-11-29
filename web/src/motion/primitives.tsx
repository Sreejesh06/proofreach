import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useMotion } from "./MotionContext";

gsap.registerPlugin(ScrollTrigger);

/**
 * Masked word-staggered editorial headline that waits for document.fonts.ready,
 * keeps full screen-reader aria-label intact, and never leaves text hidden under reduced motion.
 */
export const SplitHeadline: React.FC<{
  as?: "h1" | "h2" | "h3";
  className?: string;
  ariaLabel: string;
  immediate?: boolean;
  children: React.ReactNode;
}> = ({ as: Tag = "h2", className, ariaLabel, immediate = false, children }) => {
  const ref = useRef<HTMLHeadingElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion || freezeSeconds !== null) return;

    let cancelled = false;
    let ctx: gsap.Context | null = null;

    const run = () => {
      if (cancelled || !ref.current) return;
      const units = ref.current.querySelectorAll<HTMLElement>("[data-split-unit]");
      if (!units.length) return;

      ctx = gsap.context(() => {
        gsap.fromTo(
          units,
          { yPercent: 105, autoAlpha: 0 },
          {
            yPercent: 0,
            autoAlpha: 1,
            duration: 0.88,
            ease: "power4.out",
            stagger: 0.065,
            ...(immediate
              ? { delay: 0.06 }
              : {
                  scrollTrigger: {
                    trigger: ref.current,
                    start: "top 84%",
                    once: true,
                  },
                }),
          }
        );
      }, ref);
    };

    if (document.fonts?.ready) {
      document.fonts.ready.then(run);
    } else {
      run();
    }

    return () => {
      cancelled = true;
      ctx?.revert();
    };
  }, [reducedMotion, freezeSeconds, immediate]);

  return (
    <Tag ref={ref} className={className} aria-label={ariaLabel}>
      {children}
    </Tag>
  );
};

export const SplitLine: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <span className="motion-line-mask" aria-hidden="true">
    <span className="motion-line" data-split-unit>
      {children}
    </span>
  </span>
);

/**
 * Scroll-triggered stagger container for cards and callouts.
 */
export const RevealGroup: React.FC<{
  className?: string;
  stagger?: number;
  children: React.ReactNode;
}> = ({ className, stagger = 0.075, children }) => {
  const ref = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const items = el.querySelectorAll<HTMLElement>("[data-reveal-item]");
      if (!items.length) return;
      gsap.fromTo(
        items,
        { y: 28, autoAlpha: 0 },
        {
          y: 0,
          autoAlpha: 1,
          duration: 0.85,
          ease: "power4.out",
          stagger,
          scrollTrigger: {
            trigger: el,
            start: "top 84%",
            once: true,
          },
        }
      );
    }, ref);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds, stagger]);

  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  );
};

/**
 * Clip-path image reveal container with gentle scale-down settle.
 */
export const ClipImage: React.FC<{
  className?: string;
  children: React.ReactNode;
}> = ({ className, children }) => {
  const ref = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const img = el.querySelector("img");
      const tl = gsap.timeline({
        scrollTrigger: {
          trigger: el,
          start: "top 85%",
          once: true,
        },
      });
      tl.fromTo(
        el,
        { clipPath: "inset(0 0 100% 0)" },
        { clipPath: "inset(0 0 0% 0)", duration: 1.0, ease: "power4.out" }
      );
      if (img) {
        tl.fromTo(
          img,
          { scale: 1.08 },
          { scale: 1, duration: 1.15, ease: "power4.out" },
          0
        );
      }
    }, ref);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  return (
    <div ref={ref} className={className} data-image-reveal>
      {children}
    </div>
  );
};

/**
 * Scrubbed vertical parallax layer tied cleanly to ScrollTrigger.
 */
export const ParallaxLayer: React.FC<{
  speed?: number;
  className?: string;
  children: React.ReactNode;
}> = ({ speed = 0.14, className, children }) => {
  const ref = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      gsap.to(el, {
        y: () => window.innerHeight * speed * -1,
        ease: "none",
        scrollTrigger: {
          trigger: el,
          start: "top bottom",
          end: "bottom top",
          scrub: 1.05,
          invalidateOnRefresh: true,
        },
      });
    }, ref);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds, speed]);

  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  );
};

/**
 * GSAP quickTo magnetic wrapper disabled automatically on coarse pointers and reduced motion.
 */
export const Magnetic: React.FC<{
  strength?: number;
  cursorLabel?: string;
  className?: string;
  children: React.ReactNode;
}> = ({ strength = 0.18, cursorLabel, className, children }) => {
  const ref = useRef<HTMLDivElement | null>(null);
  const { reducedMotion } = useMotion();

  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion || window.matchMedia("(pointer: coarse)").matches) return;

    const xTo = gsap.quickTo(el, "x", { duration: 0.42, ease: "power3.out" });
    const yTo = gsap.quickTo(el, "y", { duration: 0.42, ease: "power3.out" });

    const onMove = (e: PointerEvent) => {
      const rect = el.getBoundingClientRect();
      const dx = (e.clientX - rect.left - rect.width / 2) * strength;
      const dy = (e.clientY - rect.top - rect.height / 2) * strength;
      xTo(dx);
      yTo(dy);
    };
    const onLeave = () => {
      xTo(0);
      yTo(0);
    };

    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerleave", onLeave);
    return () => {
      el.removeEventListener("pointermove", onMove);
      el.removeEventListener("pointerleave", onLeave);
    };
  }, [reducedMotion, strength]);

  return (
    <div
      ref={ref}
      className={className}
      style={{ display: "inline-flex" }}
      {...(cursorLabel ? { "data-cursor-label": cursorLabel } : {})}
    >
      {children}
    </div>
  );
};

/**
 * Single pointer-listener depth container that subtly translates [data-mouse-depth] children.
 */
export const MouseDepthStage: React.FC<{
  className?: string;
  children: React.ReactNode;
}> = ({ className, children }) => {
  const ref = useRef<HTMLDivElement | null>(null);
  const { reducedMotion } = useMotion();

  useEffect(() => {
    const section = ref.current;
    if (!section || reducedMotion || window.matchMedia("(pointer: coarse)").matches) return;

    const layers = Array.from(section.querySelectorAll<HTMLElement>("[data-mouse-depth]"));
    if (!layers.length) return;

    const setters = layers.map((layer) => ({
      depth: Number(layer.dataset.mouseDepth || 0.03),
      xTo: gsap.quickTo(layer, "x", { duration: 0.75, ease: "power3.out" }),
      yTo: gsap.quickTo(layer, "y", { duration: 0.75, ease: "power3.out" }),
    }));

    const onMove = (e: PointerEvent) => {
      const rect = section.getBoundingClientRect();
      const cx = e.clientX - rect.left - rect.width / 2;
      const cy = e.clientY - rect.top - rect.height / 2;
      setters.forEach(({ depth, xTo, yTo }) => {
        xTo(cx * depth);
        yTo(cy * depth);
      });
    };

    const onLeave = () => {
      setters.forEach(({ xTo, yTo }) => {
        xTo(0);
        yTo(0);
      });
    };

    section.addEventListener("pointermove", onMove);
    section.addEventListener("pointerleave", onLeave);
    return () => {
      section.removeEventListener("pointermove", onMove);
      section.removeEventListener("pointerleave", onLeave);
    };
  }, [reducedMotion]);

  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  );
};

/**
 * Warm terracotta/cream custom cursor pill hidden automatically on touch devices and reduced motion.
 */
export const WarmCursor: React.FC = () => {
  const cursorRef = useRef<HTMLDivElement | null>(null);
  const [label, setLabel] = useState("");
  const [visible, setVisible] = useState(false);
  const { reducedMotion } = useMotion();

  useEffect(() => {
    const cursor = cursorRef.current;
    if (!cursor || reducedMotion || window.matchMedia("(pointer: coarse)").matches) return;

    const xTo = gsap.quickTo(cursor, "x", { duration: 0.28, ease: "power3.out" });
    const yTo = gsap.quickTo(cursor, "y", { duration: 0.28, ease: "power3.out" });

    const onMove = (e: PointerEvent) => {
      if (!visible) setVisible(true);
      xTo(e.clientX);
      yTo(e.clientY);
      const target = (e.target as HTMLElement | null)?.closest<HTMLElement>("[data-cursor-label]");
      const nextLabel = target?.dataset.cursorLabel || "";
      setLabel((prev) => (prev === nextLabel ? prev : nextLabel));
    };

    const onLeaveWindow = () => setVisible(false);

    window.addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("mouseleave", onLeaveWindow);
    return () => {
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("mouseleave", onLeaveWindow);
    };
  }, [reducedMotion, visible]);

  return (
    <div
      ref={cursorRef}
      data-cursor
      aria-hidden="true"
      className={`wk-cursor ${visible ? "is-visible" : ""} ${label ? "has-label" : ""}`}
    >
      <span className="wk-cursor-dot" />
      {label ? <span className="wk-cursor-label">{label}</span> : null}
    </div>
  );
};
