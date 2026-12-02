import React, { useEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useMotion } from "../motion/MotionContext";

gsap.registerPlugin(ScrollTrigger);

interface HoodCardSpec {
  num: string;
  pill: string;
  title: string;
  detail: string;
  foot: string;
  visual: React.ReactNode;
}

const HOOD_CARDS: HoodCardSpec[] = [
  {
    num: "01",
    pill: "Free · MIT",
    title: "$0 Extra Keys",
    detail: "Uses the coding agent you already have open, with zero extra API keys or monthly SaaS bills.",
    foot: "✓ Works with your current plan",
    visual: (
      <div className="wk-hood-logo-stack" aria-hidden="true">
        <span className="wk-hood-mini-logo">
          <img src="./logos/claude.svg" alt="" width={15} height={15} />
        </span>
        <span className="wk-hood-mini-logo">
          <img src="./logos/cursor.svg" alt="" width={15} height={15} />
        </span>
        <span className="wk-hood-mini-logo">
          <img src="./logos/gemini.svg" alt="" width={15} height={15} />
        </span>
      </div>
    ),
  },
  {
    num: "02",
    pill: "Zero invention",
    title: "True to Your CV",
    detail: "Reads your real PDF resume once and only mentions projects and skills you actually shipped.",
    foot: "✓ Grounded in real work",
    visual: (
      <span className="wk-hood-icon-badge is-terracotta" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
          <path
            d="M12 3L19 6V11.5C19 16.2 15.9 19.9 12 21C8.1 19.9 5 16.2 5 11.5V6L12 3Z"
            fill="#FBECE5"
            stroke="#C85A32"
            strokeWidth="1.75"
            strokeLinejoin="round"
          />
          <path
            d="M9 12.2L11.1 14.3L15.2 9.8"
            stroke="#A84522"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
    ),
  },
  {
    num: "03",
    pill: "100% private",
    title: "Stays on Your Laptop",
    detail: "Your resume, research notes, and logins stay in a local folder and never leave your machine.",
    foot: "✓ Stored in ~/.warmknock",
    visual: (
      <span className="wk-hood-icon-badge is-amber" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
          <rect
            x="4"
            y="5"
            width="16"
            height="11"
            rx="2.2"
            fill="#FDF1E0"
            stroke="#D9822B"
            strokeWidth="1.75"
          />
          <path d="M2.5 18.5H21.5" stroke="#B8641B" strokeWidth="1.85" strokeLinecap="round" />
          <circle cx="12" cy="10.5" r="1.6" fill="#C85A32" />
        </svg>
      </span>
    ),
  },
  {
    num: "04",
    pill: "4 clean layouts",
    title: "Neat 1-Page Fit",
    detail: "Checks spacing offline so your proof sheet always fits cleanly onto one sharp, readable page.",
    foot: "✓ Ready in under a second",
    visual: (
      <div className="wk-hood-logo-stack" aria-hidden="true">
        <span className="wk-hood-mini-logo">
          <img src="./logos/gdocs.svg" alt="" width={15} height={15} />
        </span>
        <span className="wk-hood-mini-logo">
          <img src="./logos/notion.svg" alt="" width={15} height={15} />
        </span>
      </div>
    ),
  },
  {
    num: "05",
    pill: "19 tone checks",
    title: "Sounds Like You",
    detail: "Catches stiff AI filler like \"thrilled to connect\" so every note reads like a real human wrote it.",
    foot: "✓ Keeps your natural voice",
    visual: (
      <span className="wk-hood-icon-badge is-slate" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
          <path
            d="M4 17.2V20H6.8L16.4 10.4L13.6 7.6L4 17.2Z"
            fill="#ECF1F9"
            stroke="#4F638C"
            strokeWidth="1.75"
            strokeLinejoin="round"
          />
          <path
            d="M18 4L18.8 5.9L20.7 6.7L18.8 7.5L18 9.4L17.2 7.5L15.3 6.7L17.2 5.9L18 4Z"
            fill="#D9822B"
          />
        </svg>
      </span>
    ),
  },
  {
    num: "06",
    pill: "Max 15 / day",
    title: "Never Auto-Sends",
    detail: "Only saves drafts inside your Gmail Drafts folder. WarmKnock cannot send emails behind your back.",
    foot: "✓ Draft-only · You click Send",
    visual: (
      <div className="wk-hood-logo-stack" aria-hidden="true">
        <span className="wk-hood-mini-logo">
          <img src="./logos/gmail.svg" alt="" width={16} height={16} />
        </span>
      </div>
    ),
  },
];

export const ArchitectureStaircase: React.FC = () => {
  const trackRef = useRef<HTMLElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const { reducedMotion, freezeSeconds } = useMotion();

  const [activeCount, setActiveCount] = useState<number>(1);

  useEffect(() => {
    const track = trackRef.current;
    const stage = stageRef.current;
    const canvas = canvasRef.current;
    if (!track || !stage || !canvas || reducedMotion || freezeSeconds !== null) return;

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia();

      mm.add("(min-width: 980px)", () => {
        const cards = gsap.utils.toArray<HTMLElement>("[data-hood-card]", canvas);
        if (!cards.length) return;

        const computeStep = () => {
          const cardW = cards[0].offsetWidth || 232;
          const cardH = cards[0].offsetHeight || 226;
          const innerW = Math.max(320, canvas.clientWidth - 56 - cardW);
          const innerH = Math.max(180, canvas.clientHeight - cardH - 28);
          return {
            stepX: innerW / Math.max(1, cards.length - 1),
            stepY: Math.min(72, innerH / Math.max(1, cards.length - 1)),
          };
        };

        const tl = gsap.timeline({
          scrollTrigger: {
            trigger: track,
            start: "top top",
            end: "bottom bottom",
            scrub: 0.45,
            refreshPriority: 10,
            invalidateOnRefresh: true,
            onUpdate: (self) => {
              stage.style.setProperty("--progress", self.progress.toFixed(4));
              const count = Math.min(6, Math.max(1, Math.ceil(self.progress * 6)));
              setActiveCount((prev) => (prev === count ? prev : count));
            },
          },
        });

        cards.forEach((card, i) => {
          const startAt = i * 0.135;
          tl.fromTo(
            card,
            {
              x: () => computeStep().stepX * i - (i === 0 ? 12 : 44),
              y: () => computeStep().stepY * i + (i === 0 ? 28 : 126),
              scale: i === 0 ? 0.97 : 0.9,
              rotation: i === 0 ? -1 : -3,
              autoAlpha: i === 0 ? 0.86 : 0,
            },
            {
              x: () => computeStep().stepX * i,
              y: () => computeStep().stepY * i,
              scale: 1,
              rotation: 0,
              autoAlpha: 1,
              duration: 0.24,
              ease: "power2.out",
            },
            startAt
          );
        });

        // Hold 0.92 -> 1.00 with all 6 cards locked in crisp diagonal staircase
        tl.to({}, { duration: 0.08 }, 0.92);

        return () => {
          stage.style.removeProperty("--progress");
          gsap.set(cards, { clearProps: "all" });
        };
      });

      mm.add("(max-width: 979px)", () => {
        const cards = gsap.utils.toArray<HTMLElement>("[data-hood-card]", canvas);
        cards.forEach((card) => {
          gsap.fromTo(
            card,
            { y: 24, autoAlpha: 0.45 },
            {
              y: 0,
              autoAlpha: 1,
              ease: "none",
              scrollTrigger: {
                trigger: card,
                start: "top 93%",
                end: "top 68%",
                scrub: 0.35,
              },
            }
          );
        });
      });
    }, trackRef);

    return () => ctx.revert();
  }, [reducedMotion, freezeSeconds]);

  return (
    <section
      id="architecture"
      ref={trackRef}
      className="wk-hood-track"
      aria-label="Private local-first guardrails"
    >
      <div
        ref={stageRef}
        className="wk-hood-stage"
        style={{ "--progress": 0 } as React.CSSProperties}
      >
        <div ref={canvasRef} className="wk-hood-canvas">
          <div className="wk-hood-header">
            <span className="wk-eyebrow">
              <span className="wk-eyebrow-dot" />
              Private &amp; Safe By Default · 0{activeCount} / 06
            </span>
            <h2 className="wk-hood-title">
              Under the <em>hood.</em>
            </h2>
            <p className="wk-hood-sub">
              Everything runs right on your own computer. Your resume stays private, nothing gets
              made up, and zero emails ever send without you.
            </p>
          </div>

          {HOOD_CARDS.map((card, i) => (
            <article
              key={card.num}
              className="wk-hood-card"
              data-hood-card
              style={{ "--i": i } as React.CSSProperties}
            >
              <div className="wk-hood-card-top">
                <div className="wk-hood-visual-row">
                  <span className="wk-hood-num">{card.num}</span>
                  {card.visual}
                </div>
                <span className="wk-hood-metric">{card.pill}</span>
              </div>

              <div className="wk-hood-card-mid">
                <h3 className="wk-hood-card-title">{card.title}</h3>
                <p className="wk-hood-card-desc">{card.detail}</p>
              </div>

              <div className="wk-hood-card-foot">{card.foot}</div>
            </article>
          ))}

          <div className="wk-hood-corner-note">
            <span className="wk-mascot-glow">
              <picture>
                <source srcSet="./mascot/mascot-stamp.webp" type="image/webp" />
                <img
                  src="./mascot/mascot-stamp.png"
                  alt="Ember sealing local files safely"
                  width={42}
                  height={42}
                  loading="lazy"
                  decoding="async"
                />
              </picture>
            </span>
            <div>
              <div className="wk-hood-corner-title">100% Open Source (MIT) · No Cloud Account</div>
              <div className="wk-hood-corner-sub">
                Delete your local folder anytime. We never see your resume or inbox.
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
