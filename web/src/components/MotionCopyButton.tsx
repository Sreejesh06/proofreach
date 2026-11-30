import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { useMotion } from "../motion/MotionContext";

interface SparkSpec {
  deg: number;
  dist: number;
  color: string;
  r: number;
}

const SPARK_SPECS: SparkSpec[] = [
  { deg: -68, dist: 11.5, color: "#D9822B", r: 1.55 },
  { deg: -16, dist: 12.2, color: "#C85A32", r: 1.35 },
  { deg: 36, dist: 10.8, color: "#F6BD7E", r: 1.5 },
  { deg: 112, dist: 11.4, color: "#E06D5E", r: 1.35 },
  { deg: 164, dist: 12.0, color: "#D9822B", r: 1.5 },
  { deg: 218, dist: 10.8, color: "#C85A32", r: 1.4 },
];

export function triggerCommandShimmer(
  container: HTMLElement | null,
  reducedMotion: boolean
): void {
  if (!container || reducedMotion) return;

  const beam = container.querySelector<HTMLElement>("[data-shimmer-beam]");
  const codeNode =
    container.querySelector<HTMLElement>("[data-shimmer-code]") ||
    container.querySelector<HTMLElement>("code, pre, textarea");

  if (beam) {
    gsap.killTweensOf(beam);
    gsap.fromTo(
      beam,
      { xPercent: -115, opacity: 0.95 },
      {
        xPercent: 235,
        opacity: 0,
        duration: 0.62,
        ease: "power2.out",
      }
    );
  }

  if (codeNode) {
    gsap.killTweensOf(codeNode);
    gsap.timeline()
      .to(codeNode, {
        scale: 1.015,
        duration: 0.11,
        ease: "power2.out",
        transformOrigin: "50% 50%",
      })
      .to(codeNode, {
        scale: 1,
        duration: 0.18,
        ease: "power3.out",
      });
  }
}

function copyTextSafe(value: string): void {
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(value).catch(() => {});
    return;
  }
  if (typeof document !== "undefined") {
    try {
      const ta = document.createElement("textarea");
      ta.value = value;
      ta.setAttribute("readonly", "true");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      ta.style.pointerEvents = "none";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
    } catch {
      // Ignore clipboard permission restrictions in headless contexts
    }
  }
}

export interface MotionCopyButtonProps {
  text: string;
  label?: string;
  copiedLabel?: string;
  ariaLabel?: string;
  variant?: "amber" | "mocha" | "terracotta";
  size?: "sm" | "md";
  className?: string;
  shimmerTargetRef?: React.RefObject<HTMLElement | null>;
  onTriggerShimmer?: () => void;
  onCopy?: () => void;
}

export const MotionCopyButton: React.FC<MotionCopyButtonProps> = ({
  text,
  label = "Copy",
  copiedLabel = "Copied",
  ariaLabel,
  variant = "amber",
  size = "md",
  className = "",
  shimmerTargetRef,
  onTriggerShimmer,
  onCopy,
}) => {
  const btnRef = useRef<HTMLButtonElement | null>(null);
  const clipGroupRef = useRef<SVGGElement | null>(null);
  const frontSheetRef = useRef<SVGGElement | null>(null);
  const checkPathRef = useRef<SVGPathElement | null>(null);
  const ringRef = useRef<SVGCircleElement | null>(null);
  const idleLabelRef = useRef<HTMLSpanElement | null>(null);
  const copiedLabelRef = useRef<HTMLSpanElement | null>(null);
  const holdTimerRef = useRef<number | null>(null);

  const { reducedMotion } = useMotion();
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    return () => {
      if (holdTimerRef.current !== null) {
        window.clearTimeout(holdTimerRef.current);
      }
    };
  }, []);

  const handlePointerEnter = () => {
    if (copied || reducedMotion || !frontSheetRef.current) return;
    gsap.to(frontSheetRef.current, {
      y: -1.5,
      rotation: -3,
      transformOrigin: "50% 80%",
      duration: 0.18,
      ease: "power2.out",
      overwrite: "auto",
    });
  };

  const handlePointerLeave = () => {
    if (btnRef.current && !reducedMotion) {
      gsap.to(btnRef.current, {
        scale: 1,
        duration: 0.16,
        ease: "power2.out",
        overwrite: "auto",
      });
    }
    if (copied || reducedMotion || !frontSheetRef.current) return;
    gsap.to(frontSheetRef.current, {
      y: 0,
      rotation: 0,
      duration: 0.2,
      ease: "power2.out",
      overwrite: "auto",
    });
  };

  const handlePointerDown = () => {
    if (reducedMotion || !btnRef.current) return;
    gsap.to(btnRef.current, {
      scale: 0.96,
      duration: 0.09,
      ease: "power2.out",
      overwrite: "auto",
    });
  };

  const handlePointerUp = () => {
    if (reducedMotion || !btnRef.current) return;
    gsap.to(btnRef.current, {
      scale: 1,
      duration: 0.18,
      ease: "back.out(2)",
      overwrite: "auto",
    });
  };

  const resetToIdle = () => {
    setCopied(false);
    const clipGroup = clipGroupRef.current;
    const frontSheet = frontSheetRef.current;
    const checkPath = checkPathRef.current;
    const idleEl = idleLabelRef.current;
    const copiedEl = copiedLabelRef.current;

    if (reducedMotion) {
      if (checkPath) gsap.set(checkPath, { autoAlpha: 0, strokeDashoffset: 1 });
      if (clipGroup) gsap.set(clipGroup, { autoAlpha: 1, scale: 1 });
      if (frontSheet) gsap.set(frontSheet, { y: 0, rotation: 0 });
      if (copiedEl) gsap.set(copiedEl, { autoAlpha: 0, yPercent: 115 });
      if (idleEl) gsap.set(idleEl, { autoAlpha: 1, yPercent: 0 });
      return;
    }

    if (checkPath) {
      gsap.to(checkPath, {
        strokeDashoffset: 1,
        autoAlpha: 0,
        duration: 0.18,
        ease: "power2.in",
        overwrite: "auto",
      });
    }
    if (frontSheet) {
      gsap.set(frontSheet, { y: 0, rotation: 0 });
    }
    if (clipGroup) {
      gsap.fromTo(
        clipGroup,
        { scale: 0.6, autoAlpha: 0, transformOrigin: "50% 50%" },
        {
          scale: 1,
          autoAlpha: 1,
          duration: 0.24,
          delay: 0.08,
          ease: "back.out(1.7)",
          overwrite: "auto",
        }
      );
    }
    if (copiedEl) {
      gsap.to(copiedEl, {
        y: 0,
        yPercent: 115,
        autoAlpha: 0,
        duration: 0.22,
        ease: "power2.in",
        overwrite: "auto",
      });
    }
    if (idleEl) {
      gsap.fromTo(
        idleEl,
        { y: 0, yPercent: -115, autoAlpha: 0 },
        {
          y: 0,
          yPercent: 0,
          autoAlpha: 1,
          duration: 0.26,
          delay: 0.04,
          ease: "power3.out",
          overwrite: "auto",
        }
      );
    }
  };

  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    copyTextSafe(text);
    onCopy?.();
    onTriggerShimmer?.();
    triggerCommandShimmer(shimmerTargetRef?.current ?? null, reducedMotion);

    if (holdTimerRef.current !== null) {
      window.clearTimeout(holdTimerRef.current);
    }
    setCopied(true);

    const btn = btnRef.current;
    const clipGroup = clipGroupRef.current;
    const checkPath = checkPathRef.current;
    const ringEl = ringRef.current;
    const idleEl = idleLabelRef.current;
    const copiedEl = copiedLabelRef.current;

    if (reducedMotion) {
      if (clipGroup) gsap.set(clipGroup, { autoAlpha: 0 });
      if (checkPath) gsap.set(checkPath, { autoAlpha: 1, strokeDashoffset: 0 });
      if (idleEl) gsap.set(idleEl, { autoAlpha: 0, yPercent: 0 });
      if (copiedEl) gsap.set(copiedEl, { autoAlpha: 1, yPercent: 0 });
    } else {
      if (clipGroup) {
        gsap.to(clipGroup, {
          scale: 0.45,
          autoAlpha: 0,
          transformOrigin: "50% 50%",
          duration: 0.14,
          ease: "power2.in",
          overwrite: "auto",
        });
      }
      if (checkPath) {
        gsap.fromTo(
          checkPath,
          { strokeDashoffset: 1, autoAlpha: 1 },
          {
            strokeDashoffset: 0,
            autoAlpha: 1,
            duration: 0.28,
            delay: 0.06,
            ease: "power3.out",
            overwrite: "auto",
          }
        );
      }
      if (ringEl) {
        gsap.fromTo(
          ringEl,
          { scale: 0.4, opacity: 0.85, transformOrigin: "50% 50%" },
          {
            scale: 1.85,
            opacity: 0,
            duration: 0.52,
            ease: "power3.out",
            overwrite: "auto",
          }
        );
      }
      if (btn) {
        const sparks = btn.querySelectorAll<SVGCircleElement>("[data-copy-spark]");
        sparks.forEach((spark, idx) => {
          const spec = SPARK_SPECS[idx] || SPARK_SPECS[0];
          const rad = (spec.deg * Math.PI) / 180;
          gsap.fromTo(
            spark,
            { x: 0, y: 0, scale: 1, opacity: 0.95, transformOrigin: "50% 50%" },
            {
              x: Math.cos(rad) * spec.dist,
              y: Math.sin(rad) * spec.dist,
              scale: 0.2,
              opacity: 0,
              duration: 0.55,
              ease: "power3.out",
              overwrite: "auto",
            }
          );
        });
      }
      if (idleEl) {
        gsap.to(idleEl, {
          y: 0,
          yPercent: -115,
          autoAlpha: 0,
          duration: 0.22,
          ease: "power3.inOut",
          overwrite: "auto",
        });
      }
      if (copiedEl) {
        gsap.fromTo(
          copiedEl,
          { y: 0, yPercent: 115, autoAlpha: 0 },
          {
            y: 0,
            yPercent: 0,
            autoAlpha: 1,
            duration: 0.26,
            delay: 0.03,
            ease: "power3.out",
            overwrite: "auto",
          }
        );
      }
    }

    holdTimerRef.current = window.setTimeout(() => {
      holdTimerRef.current = null;
      resetToIdle();
    }, 1650);
  };

  return (
    <button
      ref={btnRef}
      type="button"
      className={`wk-motion-copy-btn wk-motion-copy-btn--${variant} wk-motion-copy-btn--${size} ${
        copied ? "is-copied" : ""
      } ${className}`.trim()}
      data-motion-copy
      data-copied={copied ? "true" : "false"}
      aria-label={ariaLabel || (copied ? copiedLabel : label)}
      onClick={handleClick}
      onPointerEnter={handlePointerEnter}
      onPointerLeave={handlePointerLeave}
      onPointerDown={handlePointerDown}
      onPointerUp={handlePointerUp}
    >
      <span className="wk-motion-copy-icon-stage" aria-hidden="true">
        <svg
          className="wk-motion-copy-svg"
          viewBox="0 0 18 18"
          width={15}
          height={15}
          fill="none"
        >
          {/* Radial ripple + 6 ember sparks */}
          <circle
            ref={ringRef}
            cx="9"
            cy="9"
            r="6.2"
            stroke="currentColor"
            strokeWidth="1.25"
            opacity="0"
          />
          {SPARK_SPECS.map((spec, idx) => (
            <circle
              key={idx}
              data-copy-spark
              cx="9"
              cy="9"
              r={spec.r}
              fill={spec.color}
              opacity="0"
            />
          ))}

          {/* Layered tactile clipboard icon */}
          <g ref={clipGroupRef} data-clip-group>
            <rect
              x="4"
              y="3.2"
              width="8.6"
              height="10.4"
              rx="2"
              stroke="currentColor"
              strokeWidth="1.35"
              opacity="0.58"
            />
            <path
              d="M6.6 2.3H10"
              stroke="currentColor"
              strokeWidth="1.4"
              strokeLinecap="round"
              opacity="0.72"
            />
            <g ref={frontSheetRef} data-clip-sheet>
              <rect
                x="6"
                y="5.2"
                width="8.6"
                height="10.4"
                rx="2"
                fill="var(--wk-copy-sheet-fill, currentColor)"
                fillOpacity="0.12"
                stroke="currentColor"
                strokeWidth="1.4"
              />
              <path
                d="M8.2 8.8H12.4M8.2 11.5H11.2"
                stroke="currentColor"
                strokeWidth="1.2"
                strokeLinecap="round"
                opacity="0.78"
              />
            </g>
          </g>

          {/* Self-drawing vector checkmark */}
          <path
            ref={checkPathRef}
            data-check-path
            d="M3.8 9.5L7.3 13L14.3 5.4"
            stroke="currentColor"
            strokeWidth="1.95"
            strokeLinecap="round"
            strokeLinejoin="round"
            pathLength={1}
            strokeDasharray={1}
            strokeDashoffset={1}
            style={{ opacity: 0, visibility: "hidden" }}
          />
        </svg>
      </span>

      <span className="wk-copy-slot-mask">
        <span ref={idleLabelRef} data-label-idle className="wk-copy-slot-text">
          {label}
        </span>
        <span
          ref={copiedLabelRef}
          data-label-copied
          className="wk-copy-slot-text is-copied-label"
          aria-hidden={!copied}
        >
          {copiedLabel}
        </span>
      </span>
    </button>
  );
};
