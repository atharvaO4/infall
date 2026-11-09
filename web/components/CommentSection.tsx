"use client";

import { useEffect, useState } from "react";
import { createComment, deleteComment, fetchComments, fetchMe, getLoginUrl } from "@/lib/api";
import type { CommentItem, User } from "@/lib/types";

interface CommentSectionProps {
  arxivId: string;
}

export function CommentSection({ arxivId }: CommentSectionProps) {
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [commentText, setCommentText] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  useEffect(() => {
    let isMounted = true;

    async function loadData() {
      try {
        const [commentsData, userData] = await Promise.all([
          fetchComments(arxivId),
          fetchMe(),
        ]);
        if (isMounted) {
          setComments(commentsData.comments);
          setTotal(commentsData.total);
          setUser(userData);
        }
      } catch (err: unknown) {
        if (isMounted) {
          setErrorMessage("Failed to load comments.");
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    }

    loadData();

    return () => {
      isMounted = false;
    };
  }, [arxivId]);

  async function handleSubmitComment(e: React.FormEvent) {
    e.preventDefault();
    const text = commentText.trim();
    if (!text) {
      setErrorMessage("Comment cannot be empty.");
      return;
    }
    if (text.length > 5000) {
      setErrorMessage("Comment cannot exceed 5000 characters.");
      return;
    }

    setSubmitting(true);
    setErrorMessage(null);

    try {
      const newComment = await createComment(arxivId, text);
      setComments((prev) => [newComment, ...prev]);
      setTotal((prev) => prev + 1);
      setCommentText("");
    } catch (err: unknown) {
      if (err instanceof Error && err.message === "unauthorized") {
        window.location.href = getLoginUrl(`/papers/${encodeURIComponent(arxivId)}#comments`);
        return;
      }
      setErrorMessage(err instanceof Error ? err.message : "Failed to post comment.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteComment(commentId: number) {
    if (deletingId !== null) return;
    setDeletingId(commentId);
    setErrorMessage(null);

    try {
      await deleteComment(commentId);
      setComments((prev) => prev.filter((c) => c.id !== commentId));
      setTotal((prev) => Math.max(0, prev - 1));
    } catch (err: unknown) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to delete comment.");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <section id="comments" aria-labelledby="comments-heading" className="border-t border-gray-200 pt-6">
      <div className="flex items-center justify-between mb-4">
        <h2 id="comments-heading" className="text-base font-bold text-gray-900">
          Discussion ({total})
        </h2>
      </div>

      {errorMessage && (
        <div role="alert" className="mb-4 border border-error bg-gray-50 text-error p-3 rounded text-xs">
          {errorMessage}
        </div>
      )}

      {/* New Comment Form or Login Prompt */}
      <div className="mb-8">
        {user && user.logged_in ? (
          <form onSubmit={handleSubmitComment} className="space-y-3">
            <label htmlFor="comment-input" className="block text-xs font-semibold text-gray-700">
              Add to the discussion
            </label>
            <textarea
              id="comment-input"
              rows={3}
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
              placeholder="Write a comment..."
              maxLength={5000}
              disabled={submitting}
              className="w-full text-sm p-3 border border-gray-300 rounded focus:outline-none focus:ring-2 focus:ring-accent bg-white text-gray-900"
            />
            <div className="flex items-center justify-between">
              <span className="text-xs text-gray-400">
                {commentText.length}/5000 characters
              </span>
              <button
                type="submit"
                disabled={submitting || !commentText.trim()}
                className="px-4 py-1.5 rounded text-xs font-medium bg-accent text-white hover:bg-accent-hover disabled:bg-gray-200 disabled:text-gray-400 focus:outline-none focus:ring-2 focus:ring-accent"
              >
                {submitting ? "Posting..." : "Post comment"}
              </button>
            </div>
          </form>
        ) : (
          <div className="border border-gray-200 bg-gray-50 p-4 rounded text-sm text-gray-700">
            <span>Want to join the discussion? </span>
            <a
              href={getLoginUrl(`/papers/${encodeURIComponent(arxivId)}#comments`)}
              className="font-semibold text-accent hover:text-accent-hover no-underline"
            >
              Log in with GitHub
            </a>
            <span> to post a comment.</span>
          </div>
        )}
      </div>

      {/* Comment List */}
      {loading ? (
        <p className="text-sm text-gray-500 py-4">Loading comments...</p>
      ) : comments.length === 0 ? (
        <p className="text-sm text-gray-500 py-4 italic">
          No comments yet. Be the first to start the discussion!
        </p>
      ) : (
        <ul className="space-y-4 list-none p-0 m-0">
          {comments.map((comment) => {
            const dateStr = new Date(comment.created_at).toLocaleDateString("en-US", {
              month: "short",
              day: "numeric",
              year: "numeric",
              hour: "2-digit",
              minute: "2-digit",
            });

            return (
              <li
                key={comment.id}
                className="border-b border-gray-100 pb-4 last:border-b-0"
              >
                <div className="flex items-center justify-between text-xs text-gray-500 mb-1">
                  <div className="flex items-center space-x-2">
                    <span className="font-semibold text-gray-800">
                      {comment.username}
                    </span>
                    <span>•</span>
                    <time dateTime={comment.created_at}>{dateStr}</time>
                  </div>
                  {comment.is_own && (
                    <button
                      type="button"
                      onClick={() => handleDeleteComment(comment.id)}
                      disabled={deletingId === comment.id}
                      className="text-gray-400 hover:text-error text-xs focus:outline-none"
                    >
                      {deletingId === comment.id ? "Deleting..." : "Delete"}
                    </button>
                  )}
                </div>
                {/* User text rendered strictly as plain text (Rule 12) */}
                <p className="text-sm text-gray-800 leading-relaxed whitespace-pre-wrap break-words">
                  {comment.body}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
