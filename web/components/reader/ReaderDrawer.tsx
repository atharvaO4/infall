"use client";

import { useEffect, useRef, useState } from "react";
import { annotationImageUrl } from "@/lib/api";
import type { AnnotationItem, AnnotationKind } from "@/lib/types";
import { CloseIcon, TrashIcon } from "../icons";

type Tab = "all" | AnnotationKind;

const TABS: { id: Tab; label: string }[] = [
  { id: "all", label: "All" },
  { id: "highlight", label: "Highlights" },
  { id: "note", label: "Notes" },
  { id: "bookmark", label: "Bookmarks" },
];

const KIND_LABEL: Record<AnnotationKind, string> = {
  highlight: "Highlight",
  note: "Note",
  bookmark: "Bookmark",
};

const KIND_CLASS: Record<AnnotationKind, string> = {
  highlight: "bg-orange-subtle text-orange-text",
  note: "bg-teal-subtle text-teal",
  bookmark: "bg-surface-strong text-ink",
};

export interface PendingCrop {
  page: number;
  dataUrl: string;
}

interface ReaderDrawerProps {
  annotations: AnnotationItem[];
  currentPage: number;
  pendingCrop: PendingCrop | null;
  onClose: () => void;
  onJump: (page: number) => void;
  onDelete: (annotation: AnnotationItem) => Promise<void>;
  onSaveNote: (body: string) => Promise<void>;
  onDiscardCrop: () => void;
}

/** Right-hand panel with the reader's own highlights, notes and bookmarks. */
export function ReaderDrawer({
  annotations,
  currentPage,
  pendingCrop,
  onClose,
  onJump,
  onDelete,
  onSaveNote,
  onDiscardCrop,
}: ReaderDrawerProps) {
  const [tab, setTab] = useState<Tab>("all");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const panelRef = useRef<HTMLElement>(null);

  // Tell floating things (the assistant's gel) to keep clear while the drawer is open.
  useEffect(() => {
    const width = panelRef.current?.offsetWidth ?? 0;
    window.dispatchEvent(new CustomEvent("infall:side-panel", { detail: { width } }));
    return () => {
      window.dispatchEvent(new CustomEvent("infall:side-panel", { detail: { width: 0 } }));
    };
  }, []);

  const shown = annotations.filter((a) => tab === "all" || a.kind === tab);
  const notePage = pendingCrop?.page ?? currentPage;

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (busy || (!text.trim() && !pendingCrop)) return;
    setBusy(true);
    setError(null);
    try {
      await onSaveNote(text.trim());
      setText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "The note was not saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside
      ref={panelRef}
      aria-label="Your notes on this paper"
      className="fixed right-0 top-16 bottom-0 z-30 w-drawer max-w-full flex flex-col bg-surface-raised border-l border-line shadow-panel animate-slide-in"
    >
      <div className="flex items-center justify-between gap-2 p-4 border-b border-line">
        <h2 className="text-base font-bold">Your notes</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close notes"
          className="w-10 h-10 inline-flex items-center justify-center rounded-full text-ink-muted transition-colors hover:text-ink hover:bg-surface-hover"
        >
          <CloseIcon />
        </button>
      </div>

      <div role="tablist" aria-label="Show" className="flex gap-1 p-2 mx-4 mt-4 rounded-full bg-surface border border-line">
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`flex-1 px-2 py-2 rounded-full text-xs transition-colors ${
              tab === id ? "bg-cream text-cream-on font-semibold" : "text-ink-muted font-medium hover:text-ink"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <ul className="flex-1 overflow-y-auto list-none m-0 p-4 space-y-3">
        {shown.length === 0 && (
          <li className="text-sm text-ink-muted p-4 text-center">
            {tab === "all"
              ? "Nothing yet. Select text to highlight it, bookmark a page, or crop a figure."
              : `No ${TABS.find((t) => t.id === tab)?.label.toLowerCase()} yet.`}
          </li>
        )}
        {shown.map((a) => (
          <li key={a.id} className="p-4 rounded-lg bg-surface border border-line">
            <div className="flex items-center gap-2 text-xs text-ink-muted">
              <span className={`px-3 py-1 rounded-full font-semibold ${KIND_CLASS[a.kind]}`}>{KIND_LABEL[a.kind]}</span>
              <button
                type="button"
                onClick={() => onJump(a.page)}
                className="px-2 py-1 rounded-full text-ink-muted underline underline-offset-4 hover:text-ink"
              >
                Page {a.page}
              </button>
              <button
                type="button"
                onClick={() => void onDelete(a)}
                aria-label={`Delete ${KIND_LABEL[a.kind].toLowerCase()} on page ${a.page}`}
                className="ml-auto w-8 h-8 inline-flex items-center justify-center rounded-full text-ink-muted transition-colors hover:text-error hover:bg-error-subtle"
              >
                <TrashIcon />
              </button>
            </div>
            {a.has_image && (
              // A private, cookie-authenticated image from the API: next/image cannot proxy it.
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={annotationImageUrl(a.id)}
                alt={`Screenshot from page ${a.page}`}
                className="mt-3 w-full rounded border border-line bg-paper"
              />
            )}
            {a.quote && (
              <blockquote className="mt-3 pl-3 border-l-2 border-orange text-sm text-ink-soft leading-relaxed">
                {a.quote}
              </blockquote>
            )}
            {a.body && <p className="mt-3 text-sm text-ink leading-relaxed whitespace-pre-wrap break-words">{a.body}</p>}
          </li>
        ))}
      </ul>

      <form onSubmit={handleSave} className="p-4 border-t border-line space-y-3">
        {pendingCrop && (
          <div className="relative">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={pendingCrop.dataUrl} alt={`New screenshot from page ${pendingCrop.page}`} className="w-full rounded border border-orange-line bg-paper" />
            <button
              type="button"
              onClick={onDiscardCrop}
              className="absolute top-2 right-2 px-3 py-1 rounded-full text-xs font-semibold bg-surface-raised text-ink border border-line"
            >
              Discard
            </button>
          </div>
        )}
        <label className="block">
          <span className="text-xs text-ink-muted">
            {pendingCrop ? `Add a note to this screenshot (page ${notePage})` : `New note on page ${notePage}`}
          </span>
          <textarea
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={5000}
            placeholder="Write a thought…"
            className="mt-2 w-full p-3 rounded-lg border border-line bg-surface text-sm text-ink placeholder:text-ink-muted focus:border-line-strong"
          />
        </label>
        {error && (
          <p role="alert" className="text-xs text-error">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy || (!text.trim() && !pendingCrop)}
          className="w-full px-5 py-2 rounded-full text-sm font-semibold bg-cream text-cream-on transition-colors hover:bg-cream-hover disabled:bg-surface-strong disabled:text-ink-faint"
        >
          {busy ? "Saving…" : pendingCrop ? "Save screenshot" : "Save note"}
        </button>
      </form>
    </aside>
  );
}
