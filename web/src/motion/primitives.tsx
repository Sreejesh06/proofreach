import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useMotion } from "./MotionContext";

gsap.registerPlugin(ScrollTrigger);

/**
 * Fixed 3px top scroll-progress bar driven monotonically from 0 to 1 across document scroll.
 */
export const ScrollProgressBar: React.FC = () => {
  const fillRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const bar = fillRef.current;
    if (!bar) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        bar,
        { scaleX: 0 },
        {
          scaleX: 1,
          ease: "none",
          scrollTrigger: {
            trigger: document.documentElement,
            start: "top top",
            end: "bottom bottom",
            scrub: true,
            refreshPriority: -20,
            invalidateOnRefresh: true,
          },
        }
      );
    });

    return () => ctx.revert();
  }, []);

  return (
    <div className="wk-scroll-progress" aria-hidden="true">
      <div ref={fillRef} className="wk-scroll-progress-fill" data-scroll-progress />
    </div>
  );
};

/**
 * Masked editorial headline that keeps screen-reader aria-label intact, honors reduced motion,
 * and scrubs smoothly into place as the section enters the viewport.
 */
export const SplitHeadline: React.FC<{
  as?: "h1" | "h2" | "h3";
  className?: string;
  ariaLabel: string;
  immediate?: boolean;
  refreshPriority?: number;
  children: React.ReactNode;
}> = ({
  as: Tag = "h2",
  className,
  ariaLabel,
  immediate = false,
  refreshPriority = 0,
  children,
}) => {
  const ref = useRef<HTMLHeadingElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  useEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion || freezeSeconds !== null) return;

    const units = el.querySelectorAll<HTMLElement>("[data-split-unit]");
    if (!units.length) return;

    const ctx = gsap.context(() => {
      if (immediate) {
        gsap.fromTo(
          units,
          { yPercent: 95, autoAlpha: 0 },
          {
            yPercent: 0,
            autoAlpha: 1,
            duration: 0.78,
            ease: "power4.out",
            stagger: 0.06,
            delay: 0.04,
          }
        );
      } else {
        gsap.fromTo(
          units,
          { yPercent: 84, autoAlpha: 0.14 },
          {
            yPercent: 0,
            autoAlpha: 1,
            stagger: 0.08,
            ease: "power2.out",
            scrollTrigger: {
              trigger: el,
              start: "top 95%",
              end: "top 68%",
              scrub: 0.35,
              refreshPriority,
              invalidateOnRefresh: true,
            },
          }
        );
      }
    }, ref);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds, immediate, refreshPriority]);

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
