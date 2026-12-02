import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { MDXProvider } from "@mdx-js/react";
import { Command } from "cmdk";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  ChevronRight,
  ExternalLink,
  FileText,
  Hash,
  Menu,
  Search,
  X,
} from "lucide-react";
import { resolveAuthorName, resolveRepoSlug } from "../lib/studioApi";
import { useMotion } from "../motion/MotionContext";
import { MotionCopyButton } from "../components/MotionCopyButton";
import { supportsCleanDocsPath } from "../App";
import {
  DocsContext,
  LAUNCHER_OPTIONS,
  LauncherId,
} from "./DocsContext";
import { MDX_COMPONENTS } from "./mdxComponents";
import {
  buildDocsSearchIndex,
  DOC_CHAPTERS,
  DOC_GROUPS,
  resolveChapterSlug,
  SearchEntry,
} from "./registry";

gsap.registerPlugin(ScrollTrigger);

function readInitialChapterSlug(): string {
  if (typeof window === "undefined") return DOC_CHAPTERS[0].slug;
  const params = new URLSearchParams(window.location.search);
  const fromQuery = (params.get("page") || params.get("doc") || "").trim().toLowerCase();
  if (fromQuery) {
    return resolveChapterSlug(fromQuery);
  }
  const pathParts = window.location.pathname.split("/").filter(Boolean);
  const maybeSlug = pathParts[pathParts.length - 1]?.replace(/\.html$/i, "") || "";
  if (maybeSlug && maybeSlug !== "docs") {
    return resolveChapterSlug(maybeSlug);
  }
  return DOC_CHAPTERS[0].slug;
}

function readStoredLauncher(): LauncherId {
  if (typeof window === "undefined") return "uvx";
  try {
    const raw = window.localStorage.getItem("wk_docs_launcher");
    if (raw === "uvx" || raw === "uv-tool" || raw === "npx" || raw === "pipx") {
      return raw;
    }
  } catch {
    // Ignore storage privacy restrictions
  }
  return "uvx";
}

function formatChapterUrl(targetSlug: string, hash?: string): string {
  const hashPart = hash ? `#${hash}` : "";
  const isOverview = targetSlug === DOC_CHAPTERS[0].slug;

  if (window.location.pathname.toLowerCase().endsWith("/docs.html")) {
    const q = isOverview ? "" : `?page=${encodeURIComponent(targetSlug)}`;
    return `./docs.html${q}${hashPart}`;
  }

  if (supportsCleanDocsPath()) {
    const q = isOverview ? "" : `?page=${encodeURIComponent(targetSlug)}`;
    return `/docs${q}${hashPart}`;
  }

  const params = new URLSearchParams(window.location.search);
  params.set("view", "docs");
  if (isOverview) {
    params.delete("page");
  } else {
    params.set("page", targetSlug);
  }
  return `${window.location.pathname}?${params.toString()}${hashPart}`;
}

export interface DocsPortalProps {
  repoSlug?: string;
  authorName?: string;
  onNavigateHome?: (sectionHref?: string) => void;
}

export const DocsPortal: React.FC<DocsPortalProps> = ({
  repoSlug: propRepoSlug,
  authorName: propAuthorName,
  onNavigateHome,
}) => {
  const repoSlug = propRepoSlug || resolveRepoSlug();
  const authorName = propAuthorName || resolveAuthorName();

  const { reducedMotion, freezeSeconds, scrollToTarget, refreshScroll } = useMotion();
  const staticMotion = reducedMotion || freezeSeconds !== null;

  const [activeSlug, setActiveSlug] = useState<string>(() => readInitialChapterSlug());
  const [launcherId, setLauncherIdState] = useState<LauncherId>(() => readStoredLauncher());
  const [activeTocId, setActiveTocId] = useState<string>("");
  const [mobileNavOpen, setMobileNavOpen] = useState<boolean>(false);
  const [searchOpen, setSearchOpen] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>("");

  const articleRef = useRef<HTMLElement | null>(null);
  const sidebarNavRef = useRef<HTMLElement | null>(null);
  const sidebarIndicatorRef = useRef<HTMLSpanElement | null>(null);
  const sidebarBtnRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const tocListRef = useRef<HTMLDivElement | null>(null);
  const tocIndicatorRef = useRef<HTMLSpanElement | null>(null);
  const tocBtnRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const quickInstallRef = useRef<HTMLDivElement | null>(null);
  const cmdkPanelRef = useRef<HTMLDivElement | null>(null);

  const activeChapterIdx = useMemo(() => {
    const idx = DOC_CHAPTERS.findIndex((c) => c.slug === activeSlug);
    return idx >= 0 ? idx : 0;
  }, [activeSlug]);

  const activeChapter = DOC_CHAPTERS[activeChapterIdx];
  const prevChapter = activeChapterIdx > 0 ? DOC_CHAPTERS[activeChapterIdx - 1] : null;
  const nextChapter =
    activeChapterIdx < DOC_CHAPTERS.length - 1 ? DOC_CHAPTERS[activeChapterIdx + 1] : null;

  const activeLauncher = useMemo(
    () => LAUNCHER_OPTIONS.find((l) => l.id === launcherId) || LAUNCHER_OPTIONS[0],
    [launcherId]
  );

  const setLauncherId = useCallback((next: LauncherId) => {
    setLauncherIdState(next);
    try {
      window.localStorage.setItem("wk_docs_launcher", next);
    } catch {
      // Ignore storage restrictions
    }
  }, []);

  const formatCli = useCallback(
    (subcommand: string) => `${activeLauncher.runPrefix} ${subcommand}`,
    [activeLauncher]
  );

  const { miniSearch, entries: allSearchEntries } = useMemo(() => buildDocsSearchIndex(), []);

  const searchResults: SearchEntry[] = useMemo(() => {
    const q = searchQuery.trim();
    if (!q) return allSearchEntries.slice(0, 10);
    const hits = miniSearch.search(q);
    return hits.slice(0, 12).map((h) => ({
      id: String(h.id),
      slug: String(h.slug),
      hash: h.hash ? String(h.hash) : undefined,
      chapterTitle: String(h.chapterTitle),
      group: String(h.group),
      heading: String(h.heading),
      snippet: String(h.snippet),
      keywords: "",
    }));
  }, [searchQuery, miniSearch, allSearchEntries]);

  const navigateChapter = useCallback(
    (slug: string, hash?: string) => {
      const targetSlug = resolveChapterSlug(slug);
      setMobileNavOpen(false);
      setSearchOpen(false);

      const nextUrl = formatChapterUrl(targetSlug, hash);
      window.history.pushState({ view: "docs", page: targetSlug }, "", nextUrl);
      setActiveSlug(targetSlug);

      window.requestAnimationFrame(() => {
        if (hash) {
          window.setTimeout(() => {
            const el = document.getElementById(hash);
            if (el) {
              scrollToTarget(el);
            }
          }, 45);
        } else {
          scrollToTarget("#top", true);
        }
      });
    },
    [scrollToTarget]
  );

  // Sync browser Back/Forward & navbar Docs button clicks
  useEffect(() => {
    const syncFromUrl = () => {
      setActiveSlug(readInitialChapterSlug());
    };
    window.addEventListener("popstate", syncFromUrl);
    window.addEventListener("wk:docs-route", syncFromUrl);
    return () => {
      window.removeEventListener("popstate", syncFromUrl);
      window.removeEventListener("wk:docs-route", syncFromUrl);
    };
  }, []);

  // Sync document title per chapter
  useEffect(() => {
    document.title = `${activeChapter.shortTitle} · WarmKnock Docs`;
    if (activeChapter.toc.length > 0) {
      setActiveTocId(activeChapter.toc[0].id);
    } else {
      setActiveTocId("");
    }
  }, [activeChapter]);

  // Global Cmd+K / Ctrl+K shortcut for instant search modal
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      } else if (e.key === "Escape" && searchOpen) {
        setSearchOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [searchOpen]);

  // Subtle spring entrance on Cmd+K modal open
  useEffect(() => {
    if (!searchOpen || staticMotion || !cmdkPanelRef.current) return;
    gsap.fromTo(
      cmdkPanelRef.current,
      { y: 12, scale: 0.97, autoAlpha: 0 },
      { y: 0, scale: 1, autoAlpha: 1, duration: 0.22, ease: "power3.out" }
    );
  }, [searchOpen, staticMotion]);

  // GPU-composited sliding indicator on Left Sidebar
  const syncSidebarIndicator = useCallback(
    (animate: boolean) => {
      const nav = sidebarNavRef.current;
      const ind = sidebarIndicatorRef.current;
      const btn = sidebarBtnRefs.current[activeSlug];
      if (!nav || !ind || !btn) return;

      const navRect = nav.getBoundingClientRect();
      const btnRect = btn.getBoundingClientRect();
      const y = btnRect.top - navRect.top;
      const h = btnRect.height;

      if (!animate || staticMotion) {
        gsap.set(ind, { y, height: h, autoAlpha: 1 });
        return;
      }
      gsap.to(ind, { y, height: h, autoAlpha: 1, duration: 0.3, ease: "expo.out" });
    },
    [activeSlug, staticMotion]
  );

  useLayoutEffect(() => {
    syncSidebarIndicator(true);
  }, [syncSidebarIndicator]);

  useEffect(() => {
    const onResize = () => syncSidebarIndicator(false);
    window.addEventListener("resize", onResize);
    if (document.fonts?.ready) {
      document.fonts.ready.then(() => syncSidebarIndicator(false));
    }
    return () => window.removeEventListener("resize", onResize);
  }, [syncSidebarIndicator]);

  // Chapter switch reveal + ScrollTrigger refresh
  useEffect(() => {
    const article = articleRef.current;
    if (!article) return;

    let ctx: gsap.Context | null = null;
    if (!staticMotion) {
      ctx = gsap.context(() => {
        const heroItems = article.querySelectorAll<HTMLElement>("[data-chapter-reveal]");
        if (heroItems.length) {
          gsap.fromTo(
            heroItems,
            { y: 8, autoAlpha: 0.35 },
            {
              y: 0,
              autoAlpha: 1,
              duration: 0.22,
              stagger: 0.025,
              ease: "power2.out",
              clearProps: "transform,opacity,visibility",
            }
          );
        }
      }, articleRef);
    }

    const rafId = window.requestAnimationFrame(() => {
      refreshScroll();
    });

    return () => {
      window.cancelAnimationFrame(rafId);
      ctx?.revert();
    };
  }, [activeSlug, staticMotion, refreshScroll]);

  // Scroll-spy for Right "On this page" TOC
  useEffect(() => {
    const headings = activeChapter.toc;
    if (!headings.length) return;

    const updateActiveHeading = () => {
      const threshold = 160;
      let current = headings[0].id;
      for (const h of headings) {
        const el = document.getElementById(h.id);
        if (!el) continue;
        const rect = el.getBoundingClientRect();
        if (rect.top <= threshold) {
          current = h.id;
        }
      }
      setActiveTocId((prev) => (prev === current ? prev : current));
    };

    updateActiveHeading();
    window.addEventListener("scroll", updateActiveHeading, { passive: true });
    return () => window.removeEventListener("scroll", updateActiveHeading);
  }, [activeChapter]);

  // Animate Right TOC terracotta rail indicator
  useLayoutEffect(() => {
    const list = tocListRef.current;
    const marker = tocIndicatorRef.current;
    const btn = activeTocId ? tocBtnRefs.current[activeTocId] : null;
    if (!list || !marker || !btn) {
      if (marker) gsap.set(marker, { autoAlpha: 0 });
      return;
    }

    const listRect = list.getBoundingClientRect();
    const btnRect = btn.getBoundingClientRect();
    const y = btnRect.top - listRect.top + 4;
    const h = Math.max(16, btnRect.height - 8);

    if (staticMotion) {
      gsap.set(marker, { y, height: h, autoAlpha: 1 });
      return;
    }
    gsap.to(marker, { y, height: h, autoAlpha: 1, duration: 0.24, ease: "power3.out" });
  }, [activeTocId, activeChapter, staticMotion]);

  const ActiveMdxComponent = activeChapter.Component;

  const handleBackHome = () => {
    if (onNavigateHome) {
      onNavigateHome();
    } else {
      window.location.href = "./index.html";
    }
  };

  return (
    <DocsContext.Provider
      value={{
        launcherId,
        launcher: activeLauncher,
        setLauncherId,
        formatCli,
        repoSlug,
        authorName,
        navigateChapter,
      }}
    >
      <div id="top" className="wkd-root">
        {/* Integrated Sticky Subbar Directly Beneath Shared Site Navbar */}
        <div className="wkd-subbar">
          <div className="wkd-subbar-inner">
            <div className="wkd-subbar-left">
              <button
                type="button"
                className="wkd-mobile-menu-btn"
                aria-label={mobileNavOpen ? "Close documentation chapters" : "Open documentation chapters"}
                aria-expanded={mobileNavOpen}
                onClick={() => setMobileNavOpen((prev) => !prev)}
              >
                {mobileNavOpen ? <X size={16} /> : <Menu size={16} />}
                <span>Chapters</span>
              </button>

              <nav className="wkd-breadcrumbs" aria-label="Documentation breadcrumb">
                <button type="button" className="wkd-crumb-home" onClick={handleBackHome}>
                  <ArrowLeft size={13} aria-hidden="true" />
                  <span>Home</span>
                </button>
                <ChevronRight size={13} className="wkd-crumb-sep" aria-hidden="true" />
                <button
                  type="button"
                  className="wkd-crumb-docs"
                  onClick={() => navigateChapter("introduction")}
                >
                  Docs
                </button>
                <ChevronRight size={13} className="wkd-crumb-sep" aria-hidden="true" />
                <span className="wkd-crumb-current">{activeChapter.shortTitle}</span>
              </nav>
            </div>

            <button
              type="button"
              className="wkd-search-trigger"
              onClick={() => setSearchOpen(true)}
              aria-label="Search documentation (Command+K)"
            >
              <Search size={14} className="wkd-search-icon" aria-hidden="true" />
              <span className="wkd-search-placeholder">Search commands, flags, guides...</span>
              <kbd className="wkd-search-kbd">⌘K</kbd>
            </button>
          </div>
        </div>

        {/* Mobile Backdrop for Slide-Over Sidebar */}
        {mobileNavOpen ? (
          <div
            className="wkd-mobile-backdrop"
            aria-hidden="true"
            onClick={() => setMobileNavOpen(false)}
          />
        ) : null}

        {/* 3-Column Documentation Layout */}
        <div className="wkd-shell">
          {/* Left Chapter Navigation Sidebar */}
          <aside
            className={`wkd-sidebar ${mobileNavOpen ? "is-open" : ""}`}
            aria-label="Documentation chapters"
          >
            <nav ref={sidebarNavRef} className="wkd-sidebar-nav">
              <span
                ref={sidebarIndicatorRef}
                className="wkd-sidebar-indicator"
                aria-hidden="true"
              />

              {DOC_GROUPS.map((groupName) => {
                const items = DOC_CHAPTERS.filter((c) => c.group === groupName);
                return (
                  <div key={groupName} className="wkd-sidebar-group">
                    <div className="wkd-sidebar-group-label">{groupName}</div>
                    <div className="wkd-sidebar-items">
                      {items.map((ch) => {
                        const isActive = ch.slug === activeSlug;
                        return (
                          <button
                            key={ch.slug}
                            ref={(el) => {
                              sidebarBtnRefs.current[ch.slug] = el;
                            }}
                            type="button"
                            className={`wkd-sidebar-link ${isActive ? "is-active" : ""}`}
                            aria-current={isActive ? "page" : undefined}
                            onClick={() => navigateChapter(ch.slug)}
                          >
                            <span>{ch.shortTitle}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </nav>

            <div className="wkd-sidebar-foot">
              <a
                href={`https://github.com/${repoSlug}/blob/main/docs/USER_GUIDE.md`}
                target="_blank"
                rel="noreferrer"
                className="wkd-sidebar-ext"
              >
                <FileText size={13} aria-hidden="true" />
                <span>USER_GUIDE.md</span>
                <ExternalLink size={12} aria-hidden="true" />
              </a>
              <a
                href={`https://github.com/${repoSlug}/blob/main/docs/ARCHITECTURE.md`}
                target="_blank"
                rel="noreferrer"
                className="wkd-sidebar-ext"
              >
                <FileText size={13} aria-hidden="true" />
                <span>ARCHITECTURE.md</span>
                <ExternalLink size={12} aria-hidden="true" />
              </a>
            </div>
          </aside>

          {/* Center MDX Article Canvas */}
          <main ref={articleRef} className="wkd-main">
            <header className="wkd-article-hero">
              <div className="wkd-article-meta" data-chapter-reveal>
                <span className="wkd-article-eyebrow">{activeChapter.eyebrow}</span>
                <span className="wkd-article-dot" aria-hidden="true">
                  ·
                </span>
                <span className="wkd-article-readtime">{activeChapter.readTime}</span>
              </div>
              <h1 className="wkd-article-title" data-chapter-reveal>
                {activeChapter.title}
              </h1>
              <p className="wkd-article-lead" data-chapter-reveal>
                {activeChapter.description}
              </p>
            </header>

            <article className="wkd-prose">
              <MDXProvider components={MDX_COMPONENTS}>
                <ActiveMdxComponent components={MDX_COMPONENTS} />
              </MDXProvider>
            </article>

            {/* Previous / Next Chapter Pager Cards */}
            <nav className="wkd-pager" aria-label="Chapter pagination">
              {prevChapter ? (
                <button
                  type="button"
                  className="wkd-pager-card is-prev"
                  onClick={() => navigateChapter(prevChapter.slug)}
                >
                  <span className="wkd-pager-dir">
                    <ArrowLeft size={13} aria-hidden="true" />
                    <span>Previous</span>
                  </span>
                  <span className="wkd-pager-title">{prevChapter.title}</span>
                </button>
              ) : (
                <div />
              )}

              {nextChapter ? (
                <button
                  type="button"
                  className="wkd-pager-card is-next"
                  onClick={() => navigateChapter(nextChapter.slug)}
                >
                  <span className="wkd-pager-dir">
                    <span>Next</span>
                    <ArrowRight size={13} aria-hidden="true" />
                  </span>
                  <span className="wkd-pager-title">{nextChapter.title}</span>
                </button>
              ) : (
                <div />
              )}
            </nav>
          </main>

          {/* Right Sticky "On This Page" Scroll-Spy TOC */}
          <aside className="wkd-toc" aria-label="On this page">
            <div className="wkd-toc-sticky">
              <div className="wkd-toc-title">On this page</div>
              <div ref={tocListRef} className="wkd-toc-list">
                <span ref={tocIndicatorRef} className="wkd-toc-marker" aria-hidden="true" />
                {activeChapter.toc.map((h) => {
                  const active = h.id === activeTocId;
                  return (
                    <button
                      key={h.id}
                      ref={(el) => {
                        tocBtnRefs.current[h.id] = el;
                      }}
                      type="button"
                      className={`wkd-toc-link level-${h.level} ${active ? "is-active" : ""}`}
                      onClick={() => {
                        setActiveTocId(h.id);
                        const el = document.getElementById(h.id);
                        if (el) scrollToTarget(el);
                      }}
                    >
                      {h.label}
                    </button>
                  );
                })}
              </div>

              <div className="wkd-toc-card">
                <div className="wkd-toc-card-head">
                  <picture>
                    <source srcSet="./mascot/mascot-scan.webp" type="image/webp" />
                    <img
                      src="./mascot/mascot-scan.png"
                      alt="Ember mascot"
                      width={32}
                      height={32}
                      loading="lazy"
                    />
                  </picture>
                  <div>
                    <div className="wkd-toc-card-title">Try zero-install</div>
                    <div className="wkd-toc-card-sub">Python 3.11+ auto-fetched</div>
                  </div>
                </div>
                <div ref={quickInstallRef} className="wkd-toc-cmd wk-cmd-shimmer-host">
                  <span className="wk-cmd-shimmer-beam" data-shimmer-beam aria-hidden="true" />
                  <code data-shimmer-code>uvx warmknock doctor</code>
                  <MotionCopyButton
                    text="uvx warmknock doctor"
                    variant="mocha"
                    size="sm"
                    shimmerTargetRef={quickInstallRef}
                    ariaLabel="Copy uvx warmknock doctor"
                  />
                </div>
              </div>
            </div>
          </aside>
        </div>

        {/* cmdk + MiniSearch Command-K Instant Search Modal */}
        {searchOpen ? (
          <div
            className="wkd-cmdk-backdrop"
            role="dialog"
            aria-modal="true"
            aria-label="Search WarmKnock documentation"
            onClick={(e) => {
              if (e.target === e.currentTarget) setSearchOpen(false);
            }}
          >
            <div ref={cmdkPanelRef} className="wkd-cmdk-modal">
              <Command label="Search documentation" shouldFilter={false}>
                <div className="wkd-cmdk-input-wrap">
                  <Search size={16} className="wkd-cmdk-search-icon" aria-hidden="true" />
                  <Command.Input
                    autoFocus
                    value={searchQuery}
                    onValueChange={setSearchQuery}
                    placeholder="Search commands (init, tiny-fix, prep), flags (--compose-only), or MCP..."
                    className="wkd-cmdk-input"
                  />
                  <button
                    type="button"
                    className="wkd-cmdk-esc"
                    onClick={() => setSearchOpen(false)}
                  >
                    ESC
                  </button>
                </div>

                <Command.List className="wkd-cmdk-list" data-lenis-prevent>
                  {searchResults.length === 0 ? (
                    <Command.Empty className="wkd-cmdk-empty">
                      No matching commands or sections found for &ldquo;{searchQuery}&rdquo;.
                    </Command.Empty>
                  ) : (
                    searchResults.map((item) => (
                      <Command.Item
                        key={item.id}
                        value={item.id}
                        onSelect={() => navigateChapter(item.slug, item.hash)}
                        className="wkd-cmdk-item"
                      >
                        <div className="wkd-cmdk-item-icon" aria-hidden="true">
                          {item.hash ? <Hash size={14} /> : <BookOpen size={14} />}
                        </div>
                        <div className="wkd-cmdk-item-body">
                          <div className="wkd-cmdk-item-title">
                            <span>{item.heading}</span>
                            <span className="wkd-cmdk-item-group">{item.group}</span>
                          </div>
                          <div className="wkd-cmdk-item-sub">{item.snippet}</div>
                        </div>
                      </Command.Item>
                    ))
                  )}
                </Command.List>
              </Command>
            </div>
          </div>
        ) : null}
      </div>
    </DocsContext.Provider>
  );
};
