"use client";

import { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import { loadPdfjs } from "@/lib/pdf";
import { enableTextSelection } from "@/lib/textSelection";
import type { AnnotationItem, HighlightColor, PageRect } from "@/lib/types";

const MARK_CLASS: Record<HighlightColor, string> = {
  orange: "bg-mark-orange",
  teal: "bg-mark-teal",
  cream: "bg-mark-cream",
};

interface PdfPageProps {
  doc: PDFDocumentProxy;
  pageNumber: number;
  /** CSS width of the page in pixels */
  width: number;
  /** height / width, used before the page itself has loaded */
  aspect: number;
  highlights: AnnotationItem[];
  cropMode: boolean;
  onCrop: (pageNumber: number, rect: PageRect, canvas: HTMLCanvasElement) => void;
}

/**
 * One PDF page: a canvas plus a selectable text layer, drawn only while the page
 * is near the viewport and released again when it scrolls far away, so long
 * papers do not hold every page in memory.
 */
export function PdfPage({ doc, pageNumber, width, aspect, highlights, cropMode, onCrop }: PdfPageProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const textRef = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(false);
  const [height, setHeight] = useState(width * aspect);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setHeight(width * aspect);
  }, [width, aspect]);

  // Render pages within about two screens of the viewport.
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const observer = new IntersectionObserver(([entry]) => setNear(entry.isIntersecting), {
      rootMargin: "200% 0px",
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    const textLayer = textRef.current;
    if (!canvas || !textLayer) return;

    if (!near) {
      // Free the bitmap; keep the box so the scroll position does not jump.
      canvas.width = 0;
      canvas.height = 0;
      textLayer.replaceChildren();
      return;
    }

    let cancelled = false;
    let renderTask: RenderTask | null = null;
    let disableSelection: (() => void) | null = null;

    (async () => {
      try {
        const pdfjs = await loadPdfjs();
        const page = await doc.getPage(pageNumber);
        if (cancelled) return;
        const scale = width / page.getViewport({ scale: 1 }).width;
        const viewport = page.getViewport({ scale });
        const ratio = window.devicePixelRatio || 1;

        canvas.width = Math.floor(viewport.width * ratio);
        canvas.height = Math.floor(viewport.height * ratio);
        canvas.style.width = `${viewport.width}px`;
        canvas.style.height = `${viewport.height}px`;
        setHeight(viewport.height);

        const context = canvas.getContext("2d");
        if (!context) return;
        renderTask = page.render({
          canvasContext: context,
          viewport,
          transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0],
        });
        await renderTask.promise;
        if (cancelled) return;

        textLayer.replaceChildren();
        textLayer.style.setProperty("--scale-factor", String(scale));
        await new pdfjs.TextLayer({
          textContentSource: page.streamTextContent(),
          container: textLayer,
          viewport,
        }).render();
        if (!cancelled) disableSelection = enableTextSelection(textLayer);
      } catch (err) {
        const name = err instanceof Error ? err.name : "";
        if (!cancelled && name !== "RenderingCancelledException") setFailed(true);
      }
    })();

    return () => {
      cancelled = true;
      renderTask?.cancel();
      disableSelection?.();
    };
  }, [near, doc, pageNumber, width]);

  return (
    <div
      ref={containerRef}
      data-page={pageNumber}
      aria-label={`Page ${pageNumber}`}
      role="region"
      className="relative mx-auto rounded-sm bg-paper shadow-page overflow-hidden"
      style={{ width, height }}
    >
      <canvas ref={canvasRef} aria-hidden="true" className="block" />

      <div aria-hidden="true" className="absolute inset-0 pointer-events-none">
        {highlights.flatMap((h) =>
          (h.rects ?? []).map((r, i) => (
            <span
              key={`${h.id}-${i}`}
              className={`absolute rounded-sm ${MARK_CLASS[h.color ?? "orange"]}`}
              style={{
                left: `${r.x * 100}%`,
                top: `${r.y * 100}%`,
                width: `${r.w * 100}%`,
                height: `${r.h * 100}%`,
              }}
            />
          )),
        )}
      </div>

      <div ref={textRef} className="textLayer" />

      {failed && (
        <p className="absolute inset-0 flex items-center justify-center text-sm text-cream-on">
          This page could not be drawn.
        </p>
      )}

      {cropMode && <CropOverlay onDone={(rect) => canvasRef.current && onCrop(pageNumber, rect, canvasRef.current)} />}
    </div>
  );
}

/** Drag a rectangle over the page; reports it in page-relative units. */
function CropOverlay({ onDone }: { onDone: (rect: PageRect) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const start = useRef<{ x: number; y: number } | null>(null);
  const [box, setBox] = useState<PageRect | null>(null);

  function point(e: React.PointerEvent) {
    const bounds = ref.current!.getBoundingClientRect();
    return {
      x: Math.min(1, Math.max(0, (e.clientX - bounds.left) / bounds.width)),
      y: Math.min(1, Math.max(0, (e.clientY - bounds.top) / bounds.height)),
    };
  }

  function handleDown(e: React.PointerEvent) {
    e.currentTarget.setPointerCapture(e.pointerId);
    start.current = point(e);
    setBox(null);
  }

  function handleMove(e: React.PointerEvent) {
    if (!start.current) return;
    const p = point(e);
    const s = start.current;
    setBox({ x: Math.min(s.x, p.x), y: Math.min(s.y, p.y), w: Math.abs(p.x - s.x), h: Math.abs(p.y - s.y) });
  }

  function handleUp() {
    start.current = null;
    if (box && box.w > 0.02 && box.h > 0.01) onDone(box);
    setBox(null);
  }

  return (
    <div
      ref={ref}
      onPointerDown={handleDown}
      onPointerMove={handleMove}
      onPointerUp={handleUp}
      className="absolute inset-0 z-20 cursor-crosshair bg-crop touch-none"
      aria-hidden="true"
    >
      {box && (
        <div
          className="absolute border-2 border-orange bg-orange-subtle"
          style={{ left: `${box.x * 100}%`, top: `${box.y * 100}%`, width: `${box.w * 100}%`, height: `${box.h * 100}%` }}
        />
      )}
    </div>
  );
}
