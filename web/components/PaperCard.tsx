import Link from "next/link";
import type { PaperListItem } from "@/lib/types";

interface PaperCardProps {
  paper: PaperListItem;
}

export function PaperCard({ paper }: PaperCardProps) {
  const formattedDate = new Date(paper.submitted_date).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });

  return (
    <article className="border-b border-gray-200 py-4">
      <div className="flex items-start justify-between gap-4">
        <div className="flex-1">
          <h2 className="text-base font-semibold leading-snug">
            <Link
              href={`/papers/${encodeURIComponent(paper.arxiv_id)}`}
              className="text-gray-900 hover:text-accent no-underline"
            >
              {paper.title}
            </Link>
          </h2>

          {paper.hook && (
            <p className="mt-1 text-sm text-gray-700 italic">{paper.hook}</p>
          )}

          <div className="mt-2 text-xs text-gray-500 flex flex-wrap items-center gap-x-2 gap-y-1">
            {paper.is_featured && (
              <>
                <span className="font-semibold text-accent">Featured</span>
                <span>•</span>
              </>
            )}
            <span>{paper.authors.slice(0, 3).join(", ")}{paper.authors.length > 3 ? " et al." : ""}</span>
            <span>•</span>
            <span className="font-mono text-gray-600">{paper.arxiv_id}</span>
            <span>•</span>
            <span>{formattedDate}</span>
            <span>•</span>
            <span>{paper.categories.join(", ")}</span>
          </div>

          <div className="mt-3 text-xs text-gray-600 flex items-center space-x-4">
            <span>▲ {paper.vote_count} {paper.vote_count === 1 ? "vote" : "votes"}</span>
            <Link
              href={`/papers/${encodeURIComponent(paper.arxiv_id)}#comments`}
              className="text-gray-600 hover:text-gray-900 no-underline"
            >
              {paper.comment_count} {paper.comment_count === 1 ? "comment" : "comments"}
            </Link>
            <a
              href={`https://arxiv.org/abs/${paper.arxiv_id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-gray-500 hover:text-gray-700"
            >
              arXiv
            </a>
            <a
              href={paper.pdf_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-gray-500 hover:text-gray-700"
            >
              PDF
            </a>
          </div>
        </div>
      </div>
    </article>
  );
}
