"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  createComment,
  deleteComment,
  fetchComments,
  redirectToLogin,
} from "@/lib/api";
import { plural, timeAgo } from "@/lib/format";
import type { CommentItem, User } from "@/lib/types";

const MAX_LENGTH = 5000;
// Deeper replies stop indenting so long threads stay readable in the narrow content column.
const MAX_INDENT_DEPTH = 4;

interface CommentNode {
  comment: CommentItem;
  replies: CommentNode[];
}

/**
 * Build the reply tree from a flat, oldest-first list. Deleted comments with no
 * remaining replies are dropped; ones with replies stay as "[deleted]" so the
 * thread keeps its shape.
 */
function buildTree(comments: CommentItem[]): CommentNode[] {
  const nodes = new Map<number, CommentNode>();
  for (const comment of comments) nodes.set(comment.id, { comment, replies: [] });

  const roots: CommentNode[] = [];
  for (const comment of comments) {
    const node = nodes.get(comment.id)!;
    const parent = comment.parent_id !== null ? nodes.get(comment.parent_id) : undefined;
    (parent ? parent.replies : roots).push(node);
  }

  const prune = (list: CommentNode[]): CommentNode[] =>
    list
      .map((node) => ({ ...node, replies: prune(node.replies) }))
      .filter((node) => !node.comment.is_deleted || node.replies.length > 0);

  // Newest conversations first; replies read top to bottom in time order.
  return prune(roots).reverse();
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

interface ComposerProps {
  label: string;
  placeholder: string;
  submitLabel: string;
  autoFocus?: boolean;
  onSubmit: (body: string) => Promise<void>;
  onCancel?: () => void;
}

function Composer({ label, placeholder, submitLabel, autoFocus, onSubmit, onCancel }: ComposerProps) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const trimmed = text.trim();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!trimmed || busy) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit(trimmed);
      setText("");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        redirectToLogin();
        return;
      }
      setError(errorText(err, "Your comment was not posted. Try again."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-2">
      <label className="block">
        <span className="sr-only">{label}</span>
        <textarea
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={placeholder}
          maxLength={MAX_LENGTH}
          disabled={busy}
          autoFocus={autoFocus}
          className="w-full text-base p-4 rounded-lg border border-line bg-surface text-ink placeholder:text-ink-muted transition-colors focus:border-line-strong"
        />
      </label>
      {error && (
        <p role="alert" className="text-xs text-error">
          {error}
        </p>
      )}
      <div className="flex items-center justify-between">
        <span className="text-xs text-ink-muted">
          {text.length}/{MAX_LENGTH}
        </span>
        <div className="flex gap-2">
          {onCancel && (
            <button
              type="button"
              onClick={onCancel}
              className="px-4 py-2 rounded-full text-sm border border-line text-ink-soft transition-colors hover:text-ink hover:border-line-strong"
            >
              Cancel
            </button>
          )}
          <button
            type="submit"
            disabled={busy || !trimmed}
            className="px-5 py-2 rounded-full text-sm font-semibold bg-cream text-cream-on transition-colors hover:bg-cream-hover disabled:bg-surface-strong disabled:text-ink-faint"
          >
            {busy ? "Posting…" : submitLabel}
          </button>
        </div>
      </div>
    </form>
  );
}

interface ThreadProps {
  nodes: CommentNode[];
  depth: number;
  user: User | null;
  replyingTo: number | null;
  setReplyingTo: (id: number | null) => void;
  onReply: (parentId: number, body: string) => Promise<void>;
  onDelete: (comment: CommentItem) => Promise<void>;
}

function Thread({ nodes, depth, ...props }: ThreadProps) {
  return (
    <ul className="list-none p-0 m-0 space-y-6">
      {nodes.map((node) => (
        <CommentView key={node.comment.id} node={node} depth={depth} {...props} />
      ))}
    </ul>
  );
}

function CommentView({
  node,
  depth,
  user,
  replyingTo,
  setReplyingTo,
  onReply,
  onDelete,
}: Omit<ThreadProps, "nodes"> & { node: CommentNode }) {
  const { comment } = node;
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDelete() {
    if (!window.confirm("Delete this comment? This cannot be undone.")) return;
    setDeleting(true);
    setError(null);
    try {
      await onDelete(comment);
    } catch (err) {
      setError(errorText(err, "The comment was not deleted. Try again."));
      setDeleting(false);
    }
  }

  return (
    <li>
      <div className="flex items-center gap-2 text-xs text-ink-muted mb-2">
        <span className="font-semibold text-sm text-ink">
          {comment.is_deleted ? "[deleted]" : comment.username}
        </span>
        <span aria-hidden="true">·</span>
        <time dateTime={comment.created_at} title={new Date(comment.created_at).toISOString()} suppressHydrationWarning>
          {timeAgo(comment.created_at)}
        </time>
      </div>

      {comment.is_deleted ? (
        <p className="text-sm italic text-ink-muted">This comment was deleted.</p>
      ) : (
        <p className="text-base text-ink-soft leading-relaxed whitespace-pre-wrap break-words">
          {comment.body}
        </p>
      )}

      {!comment.is_deleted && (
        <div className="mt-2 flex gap-1 text-xs">
          {user && (
            <button
              type="button"
              onClick={() => setReplyingTo(replyingTo === comment.id ? null : comment.id)}
              className="px-3 py-1 -ml-3 rounded-full text-ink-muted font-medium transition-colors hover:text-ink hover:bg-surface"
            >
              Reply
            </button>
          )}
          {comment.is_own && (
            <button
              type="button"
              onClick={handleDelete}
              disabled={deleting}
              className="px-3 py-1 rounded-full text-ink-muted font-medium transition-colors hover:text-error hover:bg-error-subtle disabled:text-ink-faint"
            >
              {deleting ? "Deleting…" : "Delete"}
            </button>
          )}
        </div>
      )}
      {error && (
        <p role="alert" className="mt-1 text-xs text-error">
          {error}
        </p>
      )}

      {replyingTo === comment.id && user && (
        <div className="mt-3 border-l-2 border-line pl-4">
          <Composer
            label={`Reply to ${comment.username}`}
            placeholder={`Reply to ${comment.username}…`}
            submitLabel="Reply"
            autoFocus
            onSubmit={(body) => onReply(comment.id, body)}
            onCancel={() => setReplyingTo(null)}
          />
        </div>
      )}

      {node.replies.length > 0 && (
        <div className={depth < MAX_INDENT_DEPTH ? "mt-5 border-l-2 border-line pl-4" : "mt-5"}>
          <Thread
            nodes={node.replies}
            depth={depth + 1}
            user={user}
            replyingTo={replyingTo}
            setReplyingTo={setReplyingTo}
            onReply={onReply}
            onDelete={onDelete}
          />
        </div>
      )}
    </li>
  );
}

export function CommentSection({ arxivId, user }: { arxivId: string; user: User | null }) {
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [replyingTo, setReplyingTo] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await fetchComments(arxivId);
      setComments(data.comments);
      setTotal(data.total);
    } catch (err) {
      setLoadError(errorText(err, "Comments could not be loaded."));
    } finally {
      setLoading(false);
    }
  }, [arxivId]);

  useEffect(() => {
    void load();
  }, [load]);

  const tree = useMemo(() => buildTree(comments), [comments]);

  async function post(body: string, parentId: number | null) {
    const created = await createComment(arxivId, body, parentId);
    setComments((prev) => [...prev, created]);
    setTotal((prev) => prev + 1);
    setReplyingTo(null);
  }

  async function remove(target: CommentItem) {
    await deleteComment(target.id);
    const hasReplies = comments.some((c) => c.parent_id === target.id);
    // Mirror the server: a comment with replies becomes a tombstone, a leaf disappears.
    setComments((prev) =>
      hasReplies
        ? prev.map((c) =>
            c.id === target.id ? { ...c, is_deleted: true, body: "", username: null, is_own: false } : c,
          )
        : prev.filter((c) => c.id !== target.id),
    );
    setTotal((prev) => Math.max(0, prev - 1));
  }

  return (
    <section id="comments" aria-labelledby="comments-heading" className="pt-8 border-t border-line">
      <h2 id="comments-heading" className="text-lg font-bold mb-4">
        Discussion {loading ? "" : `(${plural(total, "comment")})`}
      </h2>

      <div className="mb-8">
        {user ? (
          <Composer
            label="Add a comment"
            placeholder="What stood out to you in this paper?"
            submitLabel="Post comment"
            onSubmit={(body) => post(body, null)}
          />
        ) : (
          <p className="p-5 rounded-xl border border-line bg-surface text-sm text-ink-soft">
            <button type="button" onClick={redirectToLogin} className="font-semibold text-orange-text underline decoration-orange-line underline-offset-4 hover:text-ink">
              Log in with Google
            </button>{" "}
            to join the discussion.
          </p>
        )}
      </div>

      {loading ? (
        <p className="text-sm text-ink-muted">Loading comments…</p>
      ) : loadError ? (
        <div role="alert" className="text-sm text-error space-y-2">
          <p>{loadError}</p>
          <button type="button" onClick={() => void load()} className="text-xs text-ink-soft underline underline-offset-4 hover:text-ink">
            Try again
          </button>
        </div>
      ) : tree.length === 0 ? (
        <p className="text-sm text-ink-muted">No comments yet. Start the discussion.</p>
      ) : (
        <Thread
          nodes={tree}
          depth={0}
          user={user}
          replyingTo={replyingTo}
          setReplyingTo={setReplyingTo}
          onReply={(parentId, body) => post(body, parentId)}
          onDelete={remove}
        />
      )}
    </section>
  );
}
