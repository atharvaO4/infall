/**
 * Lazy loader for PDF.js (ADR 0010). The library is large and browser-only, so it
 * is imported on first use from a client component, never during server rendering.
 */
import type * as PdfJs from "pdfjs-dist";

let loading: Promise<typeof PdfJs> | null = null;

export function loadPdfjs(): Promise<typeof PdfJs> {
  if (!loading) {
    loading = import("pdfjs-dist").then((pdfjs) => {
      // Copied from node_modules into public/ by scripts/copy-pdf-worker.mjs.
      pdfjs.GlobalWorkerOptions.workerSrc = "/pdfjs/pdf.worker.min.mjs";
      return pdfjs;
    });
  }
  return loading;
}
