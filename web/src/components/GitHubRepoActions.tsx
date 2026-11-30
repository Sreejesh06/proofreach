import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import GitHubButton from "react-github-btn";
import { gsap } from "gsap";
import { useMotion } from "../motion/MotionContext";

interface StarCacheEntry {
  remoteStars: number | null;
  lastFetchedAt: number;
  inflight: Promise<number | null> | null;
  listeners: Set<() => void>;
}

const STAR_STORE = new Map<string, StarCacheEntry>();

function getOrCreateEntry(slug: string): StarCacheEntry {
  let entry = STAR_STORE.get(slug);
  if (!entry) {
    entry = {
      remoteStars: null,
      lastFetchedAt: 0,
      inflight: null,
      listeners: new Set(),
    };
    STAR_STORE.set(slug, entry);
  }
  return entry;
}

function notifyStarListeners(entry: StarCacheEntry): void {
  entry.listeners.forEach((fn) => fn());
}

function parseShieldsCount(raw: unknown): number | null {
  if (typeof raw === "number" && Number.isFinite(raw) && raw >= 0) {
    return Math.floor(raw);
  }
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim().toLowerCase().replace(/,/g, "");
  if (!trimmed) return null;
  if (trimmed.endsWith("k")) {
    const n = parseFloat(trimmed.slice(0, -1));
    return Number.isFinite(n) && n >= 0 ? Math.round(n * 1000) : null;
  }
  const parsed = parseInt(trimmed, 10);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
}

async function queryStarCountCascade(slug: string): Promise<number | null> {
  // 1. Primary: ungh.cc edge-cached GitHub proxy (immune to GitHub 60/hr IP rate limit)
  try {
    const r1 = await fetch(`https://ungh.cc/repos/${slug}`, { cache: "no-store" });
    if (r1.ok) {
      const d1 = (await r1.json()) as { repo?: { stars?: unknown } };
      const stars = d1?.repo?.stars;
      if (typeof stars === "number" && Number.isFinite(stars) && stars >= 0) {
        return Math.floor(stars);
      }
    }
  } catch {
    // Fall through to shields.io
  }

  // 2. Secondary: Shields.io JSON badge endpoint
  try {
    const r2 = await fetch(`https://img.shields.io/github/stars/${slug}.json`, {
      cache: "no-store",
    });
    if (r2.ok) {
      const d2 = (await r2.json()) as { value?: unknown };
      const parsed = parseShieldsCount(d2?.value);
      if (parsed !== null) {
        return parsed;
      }
    }
  } catch {
    // Fall through to GitHub REST API
  }

  // 3. Tertiary: Direct GitHub REST API
  try {
    const r3 = await fetch(`https://api.github.com/repos/${slug}`, {
      headers: { Accept: "application/vnd.github+json" },
    });
    if (r3.ok) {
      const d3 = (await r3.json()) as { stargazers_count?: unknown };
      if (
        typeof d3?.stargazers_count === "number" &&
        Number.isFinite(d3.stargazers_count) &&
        d3.stargazers_count >= 0
      ) {
        return Math.floor(d3.stargazers_count);
      }
    }
  } catch {
    // Offline or sandboxed environment; keep existing state quietly
  }

  return null;
}

function fetchSharedStars(slug: string, force = false): Promise<number | null> {
  const entry = getOrCreateEntry(slug);
  const now = Date.now();
  if (entry.inflight) return entry.inflight;
  if (!force && entry.remoteStars !== null && now - entry.lastFetchedAt < 5000) {
    return Promise.resolve(entry.remoteStars);
  }

  entry.inflight = queryStarCountCascade(slug).then((count) => {
    entry.inflight = null;
    entry.lastFetchedAt = Date.now();
    if (count !== null && count !== entry.remoteStars) {
      entry.remoteStars = count;
      notifyStarListeners(entry);
    }
    return entry.remoteStars;
  });

  return entry.inflight;
}

function readLocalStarredBaseline(slug: string): number | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(`wk-starred-${slug}`);
    if (raw === null) return null;
    if (raw === "true") return -1;
    const parsed = parseInt(raw, 10);
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : -1;
  } catch {
    return null;
  }
}

function writeLocalStarredBaseline(slug: string, baseline: number): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(`wk-starred-${slug}`, String(Math.max(0, baseline)));
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

function computeDisplayedStars(
  remoteStars: number | null,
  localBaseline: number | null
): number | null {
  if (remoteStars === null && localBaseline === null) return null;
  const baseRemote = remoteStars ?? 0;
  if (localBaseline === null) return baseRemote;
  if (localBaseline === -1) {
    return Math.max(baseRemote + 1, baseRemote);
  }
  // Once upstream catches up past the pre-click baseline, use real upstream count without double-counting +1
  if (remoteStars !== null && remoteStars > localBaseline) {
    return remoteStars;
  }
  return Math.max(baseRemote + 1, localBaseline + 1, baseRemote);
}

const STAR_SPARKS = [
  { deg: -78, dist: 19, color: "#D9822B", r: 2.0 },
  { deg: -36, dist: 22, color: "#F6BD7E", r: 1.8 },
  { deg: 8, dist: 21, color: "#C85A32", r: 1.7 },
  { deg: 48, dist: 19, color: "#D9822B", r: 1.9 },
  { deg: 108, dist: 18, color: "#F6BD7E", r: 1.6 },
  { deg: 152, dist: 21, color: "#E06D5E", r: 1.7 },
  { deg: 198, dist: 22, color: "#D9822B", r: 1.9 },
  { deg: 242, dist: 18, color: "#F6BD7E", r: 1.6 },
];

interface GitHubRepoActionsProps {
  repoSlug: string;
  variant?: "navbar" | "footer";
}

export const GitHubRepoActions: React.FC<GitHubRepoActionsProps> = ({
  repoSlug,
  variant = "navbar",
}) => {
  const cleanSlug = repoSlug.trim() || "warmknock/warmknock";
  const owner = cleanSlug.split("/")[0] || "warmknock";
  const repoHref = `https://github.com/${cleanSlug}`;
  const stargazersHref = `https://github.com/${cleanSlug}/stargazers`;
  const sponsorHref = `https://github.com/sponsors/${owner}`;

  const { reducedMotion } = useMotion();
  const [mounted, setMounted] = useState(false);
  const [remoteStars, setRemoteStars] = useState<number | null>(
    () => getOrCreateEntry(cleanSlug).remoteStars
  );
  const [localBaseline, setLocalBaseline] = useState<number | null>(() =>
    readLocalStarredBaseline(cleanSlug)
  );

  const starSlotRef = useRef<HTMLSpanElement | null>(null);
  const countLinkRef = useRef<HTMLAnchorElement | null>(null);
  const prevDigitRef = useRef<HTMLSpanElement | null>(null);
  const currDigitRef = useRef<HTMLSpanElement | null>(null);
  const lastFocusFetchRef = useRef<number>(Date.now());

  const displayedStars = computeDisplayedStars(remoteStars, localBaseline);
  const prevDisplayedRef = useRef<number | null>(displayedStars);
  const [rollingPrev, setRollingPrev] = useState<number | null>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    const entry = getOrCreateEntry(cleanSlug);
    setRemoteStars(entry.remoteStars);
    setLocalBaseline(readLocalStarredBaseline(cleanSlug));

    const syncFromStore = () => {
      setRemoteStars(entry.remoteStars);
      setLocalBaseline(readLocalStarredBaseline(cleanSlug));
    };
    entry.listeners.add(syncFromStore);
    void fetchSharedStars(cleanSlug, false);

    const onFocusOrVisible = () => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      const now = Date.now();
      if (now - lastFocusFetchRef.current > 5000) {
        lastFocusFetchRef.current = now;
        void fetchSharedStars(cleanSlug, true);
      }
    };

    window.addEventListener("focus", onFocusOrVisible);
    document.addEventListener("visibilitychange", onFocusOrVisible);
    return () => {
      entry.listeners.delete(syncFromStore);
      window.removeEventListener("focus", onFocusOrVisible);
      document.removeEventListener("visibilitychange", onFocusOrVisible);
    };
  }, [cleanSlug]);

  // Synchronously stage rollingPrev during render so prev + curr digits commit in the same frame
  if (prevDisplayedRef.current !== displayedStars) {
    const prevVal = prevDisplayedRef.current;
    prevDisplayedRef.current = displayedStars;
    if (prevVal !== null && displayedStars !== null && !reducedMotion) {
      setRollingPrev(prevVal);
    } else if (rollingPrev !== null) {
      setRollingPrev(null);
    }
  }

  // Animate smooth upward odometer roll before browser paint once rollingPrev is in DOM
  useLayoutEffect(() => {
    if (rollingPrev === null || displayedStars === null || reducedMotion) {
      if (currDigitRef.current) {
        gsap.set(currDigitRef.current, { y: 0, yPercent: 0, autoAlpha: 1 });
      }
      return;
    }

    const prevEl = prevDigitRef.current;
    const currEl = currDigitRef.current;
    const pillEl = countLinkRef.current;

    const tl = gsap.timeline({
      onComplete: () => {
        setRollingPrev(null);
      },
    });

    if (prevEl) {
      tl.fromTo(
        prevEl,
        { y: 0, yPercent: 0, autoAlpha: 1 },
        {
          y: 0,
          yPercent: -125,
          autoAlpha: 0,
          duration: 0.25,
          ease: "power3.inOut",
        },
        0
      );
    }
    if (currEl) {
      tl.fromTo(
        currEl,
        { y: 0, yPercent: 125, autoAlpha: 0 },
        {
          y: 0,
          yPercent: 0,
          autoAlpha: 1,
          duration: 0.32,
          ease: "power3.out",
        },
        0.02
      );
    }
    if (pillEl) {
      gsap.fromTo(
        pillEl,
        { scale: 1 },
        {
          keyframes: [
            { scale: 1.12, duration: 0.13, ease: "power2.out" },
            { scale: 1, duration: 0.22, ease: "back.out(2)" },
          ],
          overwrite: "auto",
        }
      );
    }

    return () => {
      tl.kill();
    };
  }, [rollingPrev, displayedStars, reducedMotion]);

  const fireGoldenStarBurst = () => {
    const host = starSlotRef.current;
    if (!host || reducedMotion) return;

    const ring = host.querySelector<SVGCircleElement>("[data-gh-spark-ring]");
    const sparks = host.querySelectorAll<SVGElement>("[data-gh-spark]");

    if (ring) {
      gsap.fromTo(
        ring,
        { scale: 0.35, opacity: 0.9, transformOrigin: "50% 50%" },
        {
          scale: 2.1,
          opacity: 0,
          duration: 0.56,
          ease: "power3.out",
          overwrite: "auto",
        }
      );
    }

    sparks.forEach((sp, idx) => {
      const spec = STAR_SPARKS[idx] || STAR_SPARKS[0];
      const rad = (spec.deg * Math.PI) / 180;
      gsap.fromTo(
        sp,
        { x: 0, y: 0, scale: 1, opacity: 1, transformOrigin: "50% 50%" },
        {
          x: Math.cos(rad) * spec.dist,
          y: Math.sin(rad) * spec.dist,
          scale: 0.18,
          opacity: 0,
          duration: 0.6,
          ease: "power3.out",
          overwrite: "auto",
        }
      );
    });
  };

  const handleStarClickCapture = (e: React.MouseEvent<HTMLSpanElement>) => {
    // Do not increment if the visitor clicked the stargazers count link itself to inspect stargazers
    const target = e.target as HTMLElement | null;
    if (target?.closest?.(".wk-gh-star-count")) {
      return;
    }

    fireGoldenStarBurst();

    const existing = readLocalStarredBaseline(cleanSlug);
    if (existing === null) {
      const base = remoteStars ?? 0;
      writeLocalStarredBaseline(cleanSlug, base);
      setLocalBaseline(base);
      const entry = getOrCreateEntry(cleanSlug);
      notifyStarListeners(entry);
    }
  };

  const hasLocallyStarred = localBaseline !== null;
  const formattedCount =
    displayedStars !== null ? displayedStars.toLocaleString("en-US") : null;

  return (
    <div
      className={`wk-gh-repo-actions wk-gh-repo-actions--${variant}`}
      data-gh-actions={variant}
    >
      <span
        ref={starSlotRef}
        className="wk-gh-widget-slot wk-gh-star-slot wk-gh-star-compound"
        onClickCapture={handleStarClickCapture}
      >
        <svg
          className="wk-gh-star-sparks"
          viewBox="0 0 40 28"
          width={40}
          height={28}
          fill="none"
          aria-hidden="true"
        >
          <circle
            data-gh-spark-ring
            cx="20"
            cy="14"
            r="10"
            stroke="#D9822B"
            strokeWidth="1.35"
            opacity="0"
          />
          {STAR_SPARKS.map((spec, idx) => (
            <circle
              key={idx}
              data-gh-spark
              cx="20"
              cy="14"
              r={spec.r}
              fill={spec.color}
              opacity="0"
            />
          ))}
        </svg>

        {mounted ? (
          <GitHubButton
            key={`star-${cleanSlug}`}
            href={repoHref}
            data-color-scheme="no-preference: light; light: light; dark: light;"
            data-icon="octicon-star"
            data-size="large"
            data-show-count="false"
            aria-label={`Star ${cleanSlug} on GitHub`}
          >
            Star
          </GitHubButton>
        ) : (
          <a
            href={repoHref}
            target="_blank"
            rel="noreferrer"
            className="wk-gh-ssr-fallback"
            aria-label={`Star ${cleanSlug} on GitHub`}
          >
            Star
          </a>
        )}

        {formattedCount !== null ? (
          <a
            ref={countLinkRef}
            href={stargazersHref}
            target="_blank"
            rel="noreferrer"
            className={`wk-gh-star-count ${hasLocallyStarred ? "is-starred" : ""}`}
            data-star-count={displayedStars}
            aria-label={`${formattedCount} stargazers on GitHub`}
          >
            <span className="wk-gh-odometer-mask">
              {rollingPrev !== null ? (
                <span
                  ref={prevDigitRef}
                  data-odom-prev
                  className="wk-gh-odometer-val is-prev"
                  aria-hidden="true"
                >
                  {rollingPrev.toLocaleString("en-US")}
                </span>
              ) : null}
              <span
                ref={currDigitRef}
                data-odom-curr
                className="wk-gh-odometer-val"
              >
                {formattedCount}
              </span>
            </span>
          </a>
        ) : null}
      </span>

      <span className="wk-gh-widget-slot wk-gh-sponsor-slot">
        {mounted ? (
          <GitHubButton
            key={`sponsor-${owner}`}
            href={sponsorHref}
            data-color-scheme="no-preference: light; light: light; dark: light;"
            data-icon="octicon-heart"
            data-size="large"
            aria-label={`Sponsor @${owner} on GitHub`}
          >
            Sponsor
          </GitHubButton>
        ) : (
          <a
            href={sponsorHref}
            target="_blank"
            rel="noreferrer"
            className="wk-gh-ssr-fallback"
            aria-label={`Sponsor @${owner} on GitHub`}
          >
            Sponsor
          </a>
        )}
      </span>
    </div>
  );
};
