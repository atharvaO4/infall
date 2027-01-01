/**
 * Makes mouse selection in PDF.js text layers behave like selecting normal text.
 *
 * A text layer is a set of absolutely positioned, invisible word boxes. When a drag
 * starts or passes over a gap between them, the browser guesses the nearest text and
 * the selection jumps. PDF.js's full viewer fixes this with an "end of content" box:
 * it covers the page while a selection is in progress and, outside Firefox, is moved
 * right after the moving end of the selection. This module does the same for our
 * reader (adapted from PDF.js `TextLayerBuilder`, Apache-2.0), and also lets a drag
 * that starts in white space begin at the nearest word.
 */

const layers = new Map<HTMLDivElement, HTMLDivElement>();
let previousRange: Range | null = null;
let listening = false;

function reset(end: HTMLDivElement, layer: HTMLDivElement) {
  layer.append(end);
  end.style.width = "";
  end.style.height = "";
  layer.classList.remove("selecting");
}

function onPointerUp() {
  layers.forEach(reset);
}

function onSelectionChange() {
  const selection = document.getSelection();
  if (!selection || selection.rangeCount === 0) {
    layers.forEach(reset);
    previousRange = null;
    return;
  }

  // Mark every text layer the selection touches, so its end-of-content box covers it.
  const active = new Set<HTMLDivElement>();
  for (let i = 0; i < selection.rangeCount; i++) {
    const range = selection.getRangeAt(i);
    layers.forEach((_, layer) => {
      if (!active.has(layer) && range.intersectsNode(layer)) active.add(layer);
    });
  }
  layers.forEach((end, layer) => {
    if (active.has(layer)) layer.classList.add("selecting");
    else reset(end, layer);
  });

  // Firefox handles the rest itself; Chromium and Safari need the box next to the
  // end of the selection that is moving.
  if (navigator.userAgent.includes("Firefox")) return;
  const range = selection.getRangeAt(0);
  const movingStart =
    previousRange !== null &&
    (range.compareBoundaryPoints(Range.END_TO_END, previousRange) === 0 ||
      range.compareBoundaryPoints(Range.START_TO_END, previousRange) === 0);
  let anchor: Node | null = movingStart ? range.startContainer : range.endContainer;
  if (anchor?.nodeType === Node.TEXT_NODE) anchor = anchor.parentNode;
  const parent = anchor instanceof Element ? anchor.parentElement : null;
  const layer = parent?.closest<HTMLDivElement>(".textLayer");
  const end = layer ? layers.get(layer) : undefined;
  if (anchor && parent && layer && end) {
    end.style.width = layer.style.width;
    end.style.height = layer.style.height;
    parent.insertBefore(end, movingStart ? anchor : anchor.nextSibling);
  }
  previousRange = range.cloneRange();
}

function listen() {
  if (listening) return;
  listening = true;
  document.addEventListener("pointerup", onPointerUp);
  window.addEventListener("blur", onPointerUp);
  document.addEventListener("keyup", onPointerUp);
  document.addEventListener("selectionchange", onSelectionChange);
}

function stopListening() {
  if (!listening || layers.size > 0) return;
  listening = false;
  document.removeEventListener("pointerup", onPointerUp);
  window.removeEventListener("blur", onPointerUp);
  document.removeEventListener("keyup", onPointerUp);
  document.removeEventListener("selectionchange", onSelectionChange);
  previousRange = null;
}

interface TextPoint {
  node: Node;
  offset: number;
}

/** The text position under a screen point, or null over a gap. */
function caretAt(x: number, y: number): TextPoint | null {
  const doc = document as Document & {
    caretPositionFromPoint?: (x: number, y: number) => { offsetNode: Node; offset: number } | null;
  };
  if (doc.caretPositionFromPoint) {
    const pos = doc.caretPositionFromPoint(x, y);
    return pos && pos.offsetNode.nodeType === Node.TEXT_NODE
      ? { node: pos.offsetNode, offset: pos.offset }
      : null;
  }
  const range = document.caretRangeFromPoint?.(x, y);
  return range && range.startContainer.nodeType === Node.TEXT_NODE
    ? { node: range.startContainer, offset: range.startOffset }
    : null;
}

/** The text position nearest to a point in a gap, preferring the closest line. */
function nearestText(layer: HTMLDivElement, x: number, y: number): TextPoint | null {
  let best: { span: HTMLElement; rect: DOMRect; score: number } | null = null;
  for (const span of Array.from(layer.querySelectorAll<HTMLElement>("span:not(.markedContent)"))) {
    const text = span.firstChild;
    if (!text || text.nodeType !== Node.TEXT_NODE || !text.textContent) continue;
    const rect = span.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    const dy = y < rect.top ? rect.top - y : y > rect.bottom ? y - rect.bottom : 0;
    const dx = x < rect.left ? rect.left - x : x > rect.right ? x - rect.right : 0;
    // Skip vertical text (like arXiv's side stamp) unless the pointer is right on it.
    if (rect.height > rect.width && (dx > 0 || dy > 0)) continue;
    // Lines are close together, columns far apart: vertical distance counts more,
    // but a nearby line in this column still beats a same-height line in the next.
    const score = dy * 4 + dx;
    if (!best || score < best.score) best = { span, rect, score };
  }
  if (!best) return null;
  const text = best.span.firstChild as Text;
  if (x <= best.rect.left) return { node: text, offset: 0 };
  if (x >= best.rect.right) return { node: text, offset: text.length };
  return caretAt(x, best.rect.top + best.rect.height / 2) ?? { node: text, offset: 0 };
}

/**
 * A drag that starts in white space would select nothing. Start it at the nearest
 * word instead and extend it with the pointer, like selecting in a text editor.
 */
function startSelectionFromGap(layer: HTMLDivElement, event: MouseEvent) {
  if (event.button !== 0 || event.detail > 1) return;
  const target = event.target as HTMLElement;
  if (target !== layer && !target.classList.contains("endOfContent")) return; // on text: native
  const start = nearestText(layer, event.clientX, event.clientY);
  const selection = document.getSelection();
  if (!start || !selection) return;

  event.preventDefault();
  if (event.shiftKey && selection.rangeCount > 0 && selection.anchorNode) {
    selection.extend(start.node, start.offset);
    return;
  }
  selection.setBaseAndExtent(start.node, start.offset, start.node, start.offset);

  const onMove = (move: MouseEvent) => {
    const focus = caretAt(move.clientX, move.clientY);
    if (!focus || !(focus.node.parentElement?.closest(".textLayer"))) return;
    selection.setBaseAndExtent(start.node, start.offset, focus.node, focus.offset);
  };
  const onUp = () => {
    document.removeEventListener("mousemove", onMove);
    document.removeEventListener("mouseup", onUp);
  };
  document.addEventListener("mousemove", onMove);
  document.addEventListener("mouseup", onUp);
}

/**
 * Adds the end-of-content box to a rendered text layer and tracks it.
 * Returns a function that stops tracking (call it before clearing the layer).
 */
export function enableTextSelection(layer: HTMLDivElement): () => void {
  const end = document.createElement("div");
  end.className = "endOfContent";
  layer.append(end);

  const onMouseDown = (event: MouseEvent) => {
    layer.classList.add("selecting");
    startSelectionFromGap(layer, event);
  };
  layer.addEventListener("mousedown", onMouseDown);
  layers.set(layer, end);
  listen();

  return () => {
    layer.removeEventListener("mousedown", onMouseDown);
    layer.classList.remove("selecting");
    end.remove();
    layers.delete(layer);
    stopListening();
  };
}
