"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import {
  ApiError,
  createAnnotation,
  deleteAnnotation,
  fetchAnnotations,
  fetchReadingProgress,
  paperPdfUrl,
  redirectToLogin,
  sendHeartbeat,
} from "@/lib/api";
import { minutesLabel, percent } from "@/lib/format";
import { loadPdfjs } from "@/lib/pdf";
import type { AnnotationItem, HighlightColor, PageRect } from "@/lib/types";
import { ArrowLeftIcon, BookmarkIcon, CropIcon, NotesIcon } from "../icons";
import { PdfPage } from "./PdfPage";
import { ReaderDrawer, type PendingCrop } from "./ReaderDrawer";

const HEARTBEAT_EVERY_SECONDS = 30;
const IDLE_AFTER_MS = 60_000;
const CROP_MAX_WIDTH = 1200;
const CROP_MAX_BASE64 = Math.floor((2 * 1024 * 1024 * 4) / 3);

interface SelectionState {
  page: number;
  text: string;
  rects: PageRect[];
  top: number;
  left: number;
}

const HIGHLIGHT_COLORS: { color: HighlightColor; label: string; swatch: string }[] = [
  { color: "orange", label: "Orange highlight", swatch: "bg-orange" },
  { color: "cream", label: "Gold highlight", swatch: "bg-mark-cream" },
  { color: "teal", label: "Teal highlight", swatch: "bg-teal" },
];

const clamp01 = (n: number) => Math.min(1, Math.max(0, n));

function byPage(a: AnnotationItem, b: AnnotationItem) {
  return a.page - b.page || a.created_at.localeCompare(b.created_at) || a.id - b.id;
}

interface ReaderProps {
  arxivId: string;
  title: string;
  signedIn: boolean;
}

/**
 * The in-site PDF reader: pages drawn with PDF.js, highlights, bookmarks, notes
 * and screenshot crops, plus reading-time and progress tracking for streaks.
 */
export function Reader({ arxivId, title, signedIn }: ReaderProps) {
  const pagesRef = useRef<HTMLDivElement>(null);
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [aspect, setAspect] = useState(11 / 8.5);
  const [width, setWidth] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [currentPage, setCurrentPage] = useState(1);
  const [progress, setProgress] = useState(0);
  const [annotations, setAnnotations] = useState<AnnotationItem[]>([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [cropMode, setCropMode] = useState(false);
  const [pendingCrop, setPendingCrop] = useState<PendingCrop | null>(null);
  const [selection, setSelection] = useState<SelectionState | null>(null);
  const [todaySeconds, setTodaySeconds] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Values the timers read without re-subscribing.
  const maxProgress = useRef(0);
  const currentPageRef = useRef(1);
  const pendingSeconds = useRef(0);
  const lastActive = useRef(Date.now());

  const pageCount = doc?.numPages ?? 0;

  const handleApiError = useCallback((err: unknown, fallback: string) => {
    if (err instanceof ApiError && err.status === 401) {
      redirectToLogin();
      return;
    }
    setNotice(err instanceof Error ? err.message : fallback);
  }, []);

  // Load the document.
  useEffect(() => {
    let cancelled = false;
    let loaded: PDFDocumentProxy | null = null;
    loadPdfjs()
      .then((pdfjs) =>
        pdfjs.getDocument({ url: paperPdfUrl(arxivId), disableRange: true, disableStream: true }).promise,
      )
      .then(async (pdf) => {
        if (cancelled) {
          await pdf.destroy();
          return;
        }
        loaded = pdf;
        const first = await pdf.getPage(1);
        const viewport = first.getViewport({ scale: 1 });
        setAspect(viewport.height / viewport.width);
        setDoc(pdf);
      })
      .catch(() => {
        if (!cancelled) setLoadError("The PDF could not be loaded from arXiv. Please try again in a moment.");
      });
    return () => {
      cancelled = true;
      void loaded?.destroy();
    };
  }, [arxivId]);

  // Fit the page width to the column.
  useEffect(() => {
    const el = pagesRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setWidth(Math.floor(el.clientWidth)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!signedIn) return;
    fetchAnnotations(arxivId)
      .then((items) => setAnnotations(items.sort(byPage)))
      .catch(() => setNotice("Your notes could not be loaded."));
  }, [arxivId, signedIn]);

  const scrollToPage = useCallback((page: number) => {
    const target = pagesRef.current?.querySelector<HTMLElement>(`[data-page="${page}"]`);
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    target?.scrollIntoView({ block: "start", behavior: reduce ? "auto" : "smooth" });
  }, []);

  const flush = useCallback(
    (keepalive = false) => {
      if (!signedIn || !doc) return;
      const seconds = Math.min(pendingSeconds.current, 120);
      pendingSeconds.current -= seconds;
      sendHeartbeat(
        {
          arxiv_id: arxivId,
          seconds,
          progress: clamp01(maxProgress.current),
          page: currentPageRef.current,
          page_count: doc.numPages,
        },
        keepalive,
      )
        .then((res) => setTodaySeconds(res.today.seconds))
        .catch(() => {
          // Reading is never interrupted by a failed heartbeat; time is retried next round.
          pendingSeconds.current += seconds;
        });
    },
    [arxivId, doc, signedIn],
  );

  // Resume where the reader left off, and record the open with a zero-second beat.
  useEffect(() => {
    if (!doc || !signedIn || width === 0) return;
    let cancelled = false;
    fetchReadingProgress(arxivId)
      .then((saved) => {
        if (cancelled) return;
        maxProgress.current = Math.max(maxProgress.current, saved.max_progress);
        if (saved.last_page > 1 && saved.last_page <= doc.numPages) {
          // Wait a frame so every page box has its height.
          requestAnimationFrame(() => scrollToPage(saved.last_page));
          setNotice(`Picked up where you left off: page ${saved.last_page}.`);
        }
      })
      .catch(() => undefined)
      .finally(() => !cancelled && flush());
    return () => {
      cancelled = true;
    };
    // Only when the document first becomes ready.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc, signedIn, width > 0]);

  // Track the current page and how far through the paper the reader has got.
  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const el = pagesRef.current;
      // Measure only once the page boxes exist, never the loading placeholder.
      if (!el || !doc || width === 0 || !el.querySelector("[data-page]")) return;
      const box = el.getBoundingClientRect();
      const viewed = clamp01((window.innerHeight - box.top) / box.height);
      setProgress(viewed);
      maxProgress.current = Math.max(maxProgress.current, viewed);

      const line = window.innerHeight * 0.4;
      for (const page of Array.from(el.querySelectorAll<HTMLElement>("[data-page]"))) {
        const r = page.getBoundingClientRect();
        if (r.top <= line && r.bottom >= line) {
          const n = Number(page.dataset.page);
          currentPageRef.current = n;
          setCurrentPage(n);
          break;
        }
      }
    };
    const onScroll = () => {
      setSelection(null);
      if (!frame) frame = requestAnimationFrame(update);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    update();
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) cancelAnimationFrame(frame);
    };
  }, [doc, width]);

  // Count active reading seconds: the tab is visible and the reader did something recently.
  useEffect(() => {
    if (!doc) return;
    const markActive = () => {
      lastActive.current = Date.now();
    };
    const events = ["scroll", "pointermove", "keydown", "wheel", "touchstart"] as const;
    events.forEach((e) => window.addEventListener(e, markActive, { passive: true }));

    const tick = setInterval(() => {
      const active = document.visibilityState === "visible" && Date.now() - lastActive.current < IDLE_AFTER_MS;
      if (active) pendingSeconds.current += 1;
      if (pendingSeconds.current >= HEARTBEAT_EVERY_SECONDS) flush();
    }, 1000);

    const onHide = () => {
      if (document.visibilityState === "hidden" && pendingSeconds.current > 0) flush(true);
    };
    const onPageHide = () => pendingSeconds.current > 0 && flush(true);
    document.addEventListener("visibilitychange", onHide);
    window.addEventListener("pagehide", onPageHide);

    return () => {
      clearInterval(tick);
      events.forEach((e) => window.removeEventListener(e, markActive));
      document.removeEventListener("visibilitychange", onHide);
      window.removeEventListener("pagehide", onPageHide);
    };
  }, [doc, flush]);

  // Escape backs out of crop mode, the selection toolbar, then the drawer.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (cropMode) setCropMode(false);
      else if (selection) setSelection(null);
      else if (drawerOpen) setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [cropMode, selection, drawerOpen]);

  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(null), 4000);
    return () => clearTimeout(id);
  }, [notice]);

  function readSelection() {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) {
      setSelection(null);
      return;
    }
    const range = sel.getRangeAt(0);
    const text = sel.toString().replace(/\s+/g, " ").trim();
    const startNode = range.startContainer;
    const startEl = startNode instanceof Element ? startNode : startNode.parentElement;
    const pageEl = startEl?.closest<HTMLElement>("[data-page]");
    if (!text || !pageEl || !pagesRef.current?.contains(pageEl)) {
      setSelection(null);
      return;
    }
    const box = pageEl.getBoundingClientRect();
    const rects = Array.from(range.getClientRects())
      .filter((r) => r.width > 1 && r.height > 1 && r.top >= box.top - 2 && r.bottom <= box.bottom + 2)
      .slice(0, 60)
      .map((r) => {
        const x = clamp01((r.left - box.left) / box.width);
        const y = clamp01((r.top - box.top) / box.height);
        return {
          x,
          y,
          w: Math.max(0.001, Math.min(1 - x, r.width / box.width)),
          h: Math.max(0.001, Math.min(1 - y, r.height / box.height)),
        };
      });
    if (rects.length === 0) return;
    const last = range.getBoundingClientRect();
    setSelection({
      page: Number(pageEl.dataset.page),
      text: text.slice(0, 2000),
      rects,
      top: Math.min(last.bottom + 8, window.innerHeight - 64),
      left: Math.max(8, Math.min(last.left, window.innerWidth - 340)),
    });
  }

  async function addHighlight(color: HighlightColor) {
    if (!selection) return;
    if (!signedIn) return redirectToLogin();
    const { page, text, rects } = selection;
    setSelection(null);
    window.getSelection()?.removeAllRanges();
    try {
      const created = await createAnnotation(arxivId, { kind: "highlight", page, color, quote: text, rects });
      setAnnotations((prev) => [...prev, created].sort(byPage));
    } catch (err) {
      handleApiError(err, "The highlight was not saved.");
    }
  }

  function askAboutSelection() {
    if (!selection) return;
    window.dispatchEvent(new CustomEvent("infall:ask", { detail: { selection: selection.text } }));
    setSelection(null);
  }

  const bookmarkHere = annotations.find((a) => a.kind === "bookmark" && a.page === currentPage);

  async function toggleBookmark() {
    if (!signedIn) return redirectToLogin();
    try {
      if (bookmarkHere) {
        await deleteAnnotation(bookmarkHere.id);
        setAnnotations((prev) => prev.filter((a) => a.id !== bookmarkHere.id));
        setNotice(`Bookmark on page ${currentPage} removed.`);
      } else {
        const created = await createAnnotation(arxivId, { kind: "bookmark", page: currentPage });
        setAnnotations((prev) => [...prev, created].sort(byPage));
        setNotice(`Page ${currentPage} bookmarked.`);
      }
    } catch (err) {
      handleApiError(err, "The bookmark was not saved.");
    }
  }

  function toggleCrop() {
    if (!signedIn) return redirectToLogin();
    setCropMode((on) => !on);
    setSelection(null);
  }

  function handleCrop(page: number, rect: PageRect, canvas: HTMLCanvasElement) {
    const sx = rect.x * canvas.width;
    const sy = rect.y * canvas.height;
    const sw = rect.w * canvas.width;
    const sh = rect.h * canvas.height;
    const scale = Math.min(1, CROP_MAX_WIDTH / sw);
    const out = document.createElement("canvas");
    out.width = Math.max(1, Math.round(sw * scale));
    out.height = Math.max(1, Math.round(sh * scale));
    out.getContext("2d")?.drawImage(canvas, sx, sy, sw, sh, 0, 0, out.width, out.height);
    const dataUrl = out.toDataURL("image/jpeg", 0.85);
    setCropMode(false);
    if (dataUrl.length > CROP_MAX_BASE64) {
      setNotice("That area is too large to save. Try a smaller crop.");
      return;
    }
    setPendingCrop({ page, dataUrl });
    setDrawerOpen(true);
  }

  async function saveNote(body: string) {
    const crop = pendingCrop;
    try {
      const created = await createAnnotation(arxivId, {
        kind: "note",
        page: crop?.page ?? currentPage,
        body: body || undefined,
        image_base64: crop ? crop.dataUrl.split(",")[1] : undefined,
      });
      setAnnotations((prev) => [...prev, created].sort(byPage));
      setPendingCrop(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) redirectToLogin();
      throw err;
    }
  }

  async function removeAnnotation(annotation: AnnotationItem) {
    try {
      await deleteAnnotation(annotation.id);
      setAnnotations((prev) => prev.filter((a) => a.id !== annotation.id));
    } catch (err) {
      handleApiError(err, "That item was not deleted.");
    }
  }

  function openDrawer() {
    if (!signedIn) return redirectToLogin();
    setDrawerOpen((open) => !open);
  }

  const highlightsByPage = new Map<number, AnnotationItem[]>();
  for (const a of annotations) {
    if (a.kind !== "highlight") continue;
    highlightsByPage.set(a.page, [...(highlightsByPage.get(a.page) ?? []), a]);
  }
  const bookmarks = annotations.filter((a) => a.kind === "bookmark");
  const toolButton = (active: boolean) =>
    `w-10 h-10 inline-flex items-center justify-center rounded-full transition-colors ${
      active ? "bg-orange-subtle text-orange-text" : "text-ink-muted hover:text-ink hover:bg-surface-hover"
    }`;

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 h-16 px-4 flex items-center gap-3 bg-surface-raised border-b border-line">
        <Link
          href={`/papers/${encodeURIComponent(arxivId)}`}
          aria-label="Back to the paper page"
          className="w-10 h-10 shrink-0 inline-flex items-center justify-center rounded-full text-ink-muted no-underline transition-colors hover:text-ink hover:bg-surface-hover"
        >
          <ArrowLeftIcon />
        </Link>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-bold text-ink">{title}</p>
          <p className="text-xs text-ink-muted">
            {pageCount > 0 ? `Page ${currentPage} of ${pageCount}` : "Loading…"}
            {" · "}
            <span className="text-orange-text font-semibold">{percent(progress)}</span>
            {todaySeconds !== null && <span> · {minutesLabel(todaySeconds)} read today</span>}
          </p>
        </div>
        <div role="toolbar" aria-label="Reader tools" className="flex items-center gap-1">
          <button
            type="button"
            onClick={toggleCrop}
            aria-pressed={cropMode}
            aria-label="Crop a screenshot into your notes"
            title="Crop a screenshot"
            className={toolButton(cropMode)}
          >
            <CropIcon />
          </button>
          <button
            type="button"
            onClick={() => void toggleBookmark()}
            aria-pressed={Boolean(bookmarkHere)}
            aria-label={bookmarkHere ? `Remove bookmark on page ${currentPage}` : `Bookmark page ${currentPage}`}
            title="Bookmark this page"
            className={toolButton(Boolean(bookmarkHere))}
          >
            <BookmarkIcon />
          </button>
          <button
            type="button"
            onClick={openDrawer}
            aria-expanded={drawerOpen}
            className="ml-1 h-10 px-4 inline-flex items-center gap-2 rounded-full text-sm font-semibold border border-line-strong text-ink transition-colors hover:bg-surface-hover"
          >
            <NotesIcon />
            <span className="hidden sm:inline">Notes</span>
            {annotations.length > 0 && <span className="text-orange-text">{annotations.length}</span>}
          </button>
        </div>
      </header>

      {pageCount > 0 && (
        <nav aria-label="Reading progress" className="hidden md:block fixed left-6 top-16 bottom-8 py-8 w-1 z-10">
          <div className="relative h-full w-1 rounded-full bg-surface-strong">
            <div className="w-1 rounded-full bg-orange" style={{ height: percent(progress) }} />
            {bookmarks.map((b) => (
              <button
                key={b.id}
                type="button"
                onClick={() => scrollToPage(b.page)}
                aria-label={`Go to bookmark on page ${b.page}`}
                className="absolute -left-2 w-5 h-2 rounded-full bg-orange-text"
                style={{ top: `${((b.page - 1) / pageCount) * 100}%` }}
              />
            ))}
          </div>
        </nav>
      )}

      {cropMode && (
        <p className="sticky top-16 z-30 py-2 text-center text-sm bg-orange-subtle text-orange-text">
          Drag over a figure or passage to save it to your notes. Press Escape to cancel.
        </p>
      )}

      <main className="px-4 py-8">
        <div
          ref={pagesRef}
          onPointerUp={() => !cropMode && setTimeout(readSelection, 0)}
          onKeyUp={() => !cropMode && readSelection()}
          className="mx-auto max-w-reader flex flex-col gap-6"
        >
          {loadError ? (
            <div role="alert" className="p-6 rounded-xl border border-error bg-error-subtle text-sm">
              <p className="font-semibold text-error">{loadError}</p>
              <p className="mt-2 text-ink-soft">
                You can still{" "}
                <a href={`https://arxiv.org/abs/${encodeURIComponent(arxivId)}`} target="_blank" rel="noopener noreferrer">
                  open it on arXiv
                </a>
                .
              </p>
            </div>
          ) : !doc || width === 0 ? (
            <div aria-busy="true" className="w-full rounded-sm bg-surface-strong animate-pulse" style={{ aspectRatio: `1 / ${aspect}` }}>
              <span className="sr-only">Loading the PDF…</span>
            </div>
          ) : (
            Array.from({ length: pageCount }, (_, i) => (
              <div key={i + 1} className="scroll-mt-24">
                <PdfPage
                  doc={doc}
                  pageNumber={i + 1}
                  width={width}
                  aspect={aspect}
                  highlights={highlightsByPage.get(i + 1) ?? []}
                  cropMode={cropMode}
                  onCrop={handleCrop}
                />
              </div>
            ))
          )}
          {!signedIn && doc && (
            <p className="p-5 rounded-xl border border-line bg-surface text-sm text-ink-soft text-center">
              <button type="button" onClick={redirectToLogin} className="font-semibold text-orange-text underline underline-offset-4">
                Log in with Google
              </button>{" "}
              to highlight, keep notes and build a reading streak.
            </p>
          )}
        </div>
      </main>

      {selection && (
        <div
          role="toolbar"
          aria-label="Selected text"
          className="fixed z-50 flex items-center gap-2 p-2 rounded-full bg-surface-raised border border-line-strong shadow-panel"
          style={{ top: selection.top, left: selection.left }}
        >
          {HIGHLIGHT_COLORS.map(({ color, label, swatch }) => (
            <button
              key={color}
              type="button"
              onClick={() => void addHighlight(color)}
              aria-label={label}
              title={label}
              className={`w-8 h-8 rounded-full border-2 border-line-strong transition hover:border-cream ${swatch}`}
            />
          ))}
          <button
            type="button"
            onClick={askAboutSelection}
            className="ml-1 h-8 px-4 rounded-full text-xs font-semibold bg-cream text-cream-on transition-colors hover:bg-cream-hover"
          >
            Ask InFall
          </button>
        </div>
      )}

      {drawerOpen && (
        <ReaderDrawer
          annotations={annotations}
          currentPage={currentPage}
          pendingCrop={pendingCrop}
          onClose={() => setDrawerOpen(false)}
          onJump={scrollToPage}
          onDelete={removeAnnotation}
          onSaveNote={saveNote}
          onDiscardCrop={() => setPendingCrop(null)}
        />
      )}

      <p
        aria-live="polite"
        className={`fixed left-1/2 bottom-8 z-50 -translate-x-1/2 px-5 py-3 rounded-full text-sm bg-surface-raised border border-line text-ink shadow-panel transition ${
          notice ? "opacity-100" : "opacity-0 pointer-events-none"
        }`}
      >
        {notice}
      </p>
    </div>
  );
}
