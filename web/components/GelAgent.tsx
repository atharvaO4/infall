"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, askAssistant, getLoginUrl } from "@/lib/api";
import type { AssistantTurn } from "@/lib/types";
import { CloseIcon, SendIcon } from "./icons";

const SIZE = 60;
const MARGIN = 20;
const STORAGE_KEY = "infall:gel-position";
const HISTORY_TURNS = 10;
const MESSAGE_MAX = 2000;

interface Position {
  x: number;
  y: number;
}

interface ChatLine extends AssistantTurn {
  id: number;
  selection?: string;
}

/** The arXiv id of the paper on screen, from /papers/<id> or /papers/<id>/read. */
function paperFromPath(pathname: string | null): string | null {
  const match = pathname?.match(/^\/papers\/([^/]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

function clampToScreen(p: Position): Position {
  return {
    x: Math.min(Math.max(MARGIN, p.x), window.innerWidth - SIZE - MARGIN),
    y: Math.min(Math.max(MARGIN + 64, p.y), window.innerHeight - SIZE - MARGIN),
  };
}

/** Snap to the nearer side edge, keeping the height the reader chose. */
function snapToEdge(p: Position): Position {
  const left = p.x + SIZE / 2 < window.innerWidth / 2;
  return clampToScreen({ x: left ? MARGIN : window.innerWidth - SIZE - MARGIN, y: p.y });
}

/**
 * InFall's reading assistant: a wobbling gel that can be dragged anywhere and
 * snaps to the nearest edge. Tapping it opens a chat about the paper on screen.
 */
export function GelAgent() {
  const pathname = usePathname();
  const arxivId = paperFromPath(pathname);

  const [position, setPosition] = useState<Position | null>(null);
  const [dragging, setDragging] = useState(false);
  const [open, setOpen] = useState(false);
  const [excited, setExcited] = useState(false);
  const [lines, setLines] = useState<ChatLine[]>([]);
  const [draft, setDraft] = useState("");
  const [selection, setSelection] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsLogin, setNeedsLogin] = useState(false);
  // Width of a side panel open on the right (the reader's notes), to stay clear of it.
  const [rightInset, setRightInset] = useState(0);

  const drag = useRef<{ dx: number; dy: number; startX: number; startY: number; moved: boolean } | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const listRef = useRef<HTMLOListElement>(null);
  const nextId = useRef(1);

  // Place the gel where it was left last time, or bottom right.
  useEffect(() => {
    let saved: Position | null = null;
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) saved = JSON.parse(raw) as Position;
    } catch {
      saved = null;
    }
    setPosition(
      clampToScreen(saved ?? { x: window.innerWidth - SIZE - MARGIN, y: window.innerHeight - SIZE - MARGIN }),
    );
    const onResize = () => setPosition((p) => (p ? snapToEdge(p) : p));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // A new paper is a new conversation.
  useEffect(() => {
    setLines([]);
    setSelection(null);
    setError(null);
  }, [arxivId]);

  // Wobble faster while the reader has text selected: the gel is ready to help.
  useEffect(() => {
    const onSelect = () => {
      const sel = window.getSelection();
      setExcited(Boolean(sel && !sel.isCollapsed && sel.toString().trim()));
    };
    document.addEventListener("selectionchange", onSelect);
    return () => document.removeEventListener("selectionchange", onSelect);
  }, []);

  // The reader's "Ask InFall" button sends the selected passage here.
  useEffect(() => {
    const onAsk = (e: Event) => {
      const detail = (e as CustomEvent<{ selection?: string }>).detail;
      setSelection(detail?.selection?.slice(0, MESSAGE_MAX) ?? null);
      setOpen(true);
    };
    window.addEventListener("infall:ask", onAsk);
    return () => window.removeEventListener("infall:ask", onAsk);
  }, []);

  useEffect(() => {
    const onPanel = (e: Event) => setRightInset((e as CustomEvent<{ width: number }>).detail?.width ?? 0);
    window.addEventListener("infall:side-panel", onPanel);
    return () => window.removeEventListener("infall:side-panel", onPanel);
  }, []);

  useEffect(() => {
    listRef.current?.lastElementChild?.scrollIntoView({ block: "end" });
  }, [lines, busy]);

  // Put the cursor in the question box whenever the panel opens or a passage arrives.
  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open, selection]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  function onPointerDown(e: React.PointerEvent<HTMLButtonElement>) {
    if (!position) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = {
      dx: e.clientX - position.x,
      dy: e.clientY - position.y,
      startX: e.clientX,
      startY: e.clientY,
      moved: false,
    };
  }

  function onPointerMove(e: React.PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    if (!d) return;
    if (!d.moved && Math.hypot(e.clientX - d.startX, e.clientY - d.startY) < 6) return;
    d.moved = true;
    setDragging(true);
    setPosition(clampToScreen({ x: e.clientX - d.dx, y: e.clientY - d.dy }));
  }

  function onPointerUp() {
    const d = drag.current;
    drag.current = null;
    setDragging(false);
    if (!d) return;
    if (d.moved) {
      setPosition((p) => {
        if (!p) return p;
        const snapped = snapToEdge(p);
        try {
          localStorage.setItem(STORAGE_KEY, JSON.stringify(snapped));
        } catch {
          // Private mode: the position simply is not remembered.
        }
        return snapped;
      });
    } else {
      setOpen((o) => !o);
    }
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLButtonElement>) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setOpen((o) => !o);
    }
  }

  const send = useCallback(
    async (e?: React.FormEvent) => {
      e?.preventDefault();
      const message = draft.trim();
      if (!message || busy) return;
      const history: AssistantTurn[] = lines.slice(-HISTORY_TURNS).map(({ role, content }) => ({ role, content }));
      const quoted = selection ?? undefined;
      setLines((prev) => [...prev, { id: nextId.current++, role: "user", content: message, selection: quoted }]);
      setDraft("");
      setSelection(null);
      setError(null);
      setBusy(true);
      try {
        const res = await askAssistant({ message, arxiv_id: arxivId ?? undefined, selection: quoted, history });
        setLines((prev) => [...prev, { id: nextId.current++, role: "assistant", content: res.reply }]);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) setNeedsLogin(true);
        else setError(err instanceof Error ? err.message : "The assistant could not answer just now.");
      } finally {
        setBusy(false);
      }
    },
    [arxivId, busy, draft, lines, selection],
  );

  if (!position) return null;

  // Shown position: dodge a right-hand side panel without forgetting the chosen spot.
  const shownX = rightInset
    ? Math.max(MARGIN, Math.min(position.x, window.innerWidth - rightInset - SIZE - MARGIN))
    : position.x;

  const panelOnLeft = shownX + SIZE / 2 < window.innerWidth / 2;
  const panelAbove = position.y > window.innerHeight / 2;
  const loginHref = getLoginUrl(pathname ?? "/");

  return (
    <>
      <button
        type="button"
        aria-label={open ? "Close the reading assistant" : "Open the reading assistant"}
        aria-expanded={open}
        aria-controls="infall-assistant"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onKeyDown={onKeyDown}
        onClick={(e) => e.preventDefault()}
        className={`gel fixed z-50 touch-none select-none ${excited || busy ? "gel-excited" : ""} ${
          dragging ? "cursor-grabbing scale-110" : "cursor-grab transition-[left,top,transform] duration-500"
        }`}
        style={{ left: shownX, top: position.y, width: SIZE, height: SIZE }}
      >
        <span aria-hidden="true" className="absolute left-4 top-3 w-3 h-2 rounded-full bg-gel-shine" />
      </button>

      {open && (
        <section
          id="infall-assistant"
          aria-label="Reading assistant"
          className="fixed z-50 w-panel max-w-panel flex flex-col rounded-xl bg-surface-raised border border-line-strong shadow-panel animate-rise"
          style={{
            [panelOnLeft ? "left" : "right"]: MARGIN + (panelOnLeft ? 0 : rightInset),
            ...(panelAbove
              ? { bottom: window.innerHeight - position.y + 12 }
              : { top: position.y + SIZE + 12 }),
            maxHeight: "min(70vh, 560px)",
          }}
        >
          <header className="flex items-start justify-between gap-2 p-4 border-b border-line">
            <div>
              <h2 className="text-base font-bold">Ask InFall</h2>
              <p className="text-xs text-ink-muted">
                {arxivId ? "About this paper's abstract and summary" : "Research questions, in plain words"}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close the reading assistant"
              className="w-8 h-8 inline-flex items-center justify-center rounded-full text-ink-muted hover:text-ink hover:bg-surface-hover"
            >
              <CloseIcon />
            </button>
          </header>

          <ol ref={listRef} aria-live="polite" className="flex-1 overflow-y-auto list-none m-0 p-4 space-y-3">
            {lines.length === 0 && !busy && (
              <li className="text-sm text-ink-muted">
                {arxivId
                  ? "Ask what the paper claims, what a term means, or select a passage in the reader and tap “Ask InFall”."
                  : "Open a paper to ask about it, or ask any research question."}
              </li>
            )}
            {lines.map((line) => (
              <li key={line.id} className={line.role === "user" ? "flex justify-end" : "flex"}>
                <div
                  className={`max-w-full px-4 py-3 rounded-lg text-sm leading-relaxed whitespace-pre-wrap break-words ${
                    line.role === "user" ? "bg-cream text-cream-on" : "bg-surface border border-line text-ink"
                  }`}
                >
                  {line.selection && (
                    <span className="block mb-2 pl-2 border-l-2 border-orange text-xs opacity-80 line-clamp-3">
                      {line.selection}
                    </span>
                  )}
                  {line.content}
                </div>
              </li>
            ))}
            {busy && (
              <li className="text-sm text-ink-muted" aria-label="The assistant is thinking">
                Thinking…
              </li>
            )}
          </ol>

          <div className="p-4 border-t border-line space-y-2">
            {needsLogin ? (
              <p className="text-sm text-ink-soft">
                <a href={loginHref} className="font-semibold">
                  Log in with Google
                </a>{" "}
                to ask the assistant.
              </p>
            ) : (
              <form onSubmit={send} className="space-y-2">
                {selection && (
                  <div className="flex items-start gap-2 p-2 rounded bg-orange-subtle text-xs text-orange-text">
                    <span className="flex-1 line-clamp-2">“{selection}”</span>
                    <button
                      type="button"
                      onClick={() => setSelection(null)}
                      aria-label="Remove the quoted passage"
                      className="shrink-0 underline"
                    >
                      Remove
                    </button>
                  </div>
                )}
                {error && (
                  <p role="alert" className="text-xs text-error">
                    {error}
                  </p>
                )}
                <div className="flex items-end gap-2">
                  <label className="flex-1">
                    <span className="sr-only">Your question</span>
                    <textarea
                      ref={inputRef}
                      rows={2}
                      value={draft}
                      maxLength={MESSAGE_MAX}
                      onChange={(e) => setDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          void send();
                        }
                      }}
                      placeholder="Ask a question…"
                      className="w-full p-3 rounded-lg border border-line bg-surface text-sm text-ink placeholder:text-ink-muted resize-none"
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={busy || !draft.trim()}
                    aria-label="Send"
                    className="w-10 h-10 shrink-0 inline-flex items-center justify-center rounded-full bg-cream text-cream-on transition-colors hover:bg-cream-hover disabled:bg-surface-strong disabled:text-ink-faint"
                  >
                    <SendIcon />
                  </button>
                </div>
                <p className="text-xs text-ink-faint">AI answers can be wrong. Check the paper.</p>
              </form>
            )}
          </div>
        </section>
      )}
    </>
  );
}
