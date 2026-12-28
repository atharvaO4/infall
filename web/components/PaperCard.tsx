import Link from "next/link";
import { plural, shortAuthors, timeAgo } from "@/lib/format";
import type { PaperListItem } from "@/lib/types";
import { VoteButton } from "./VoteButton";

export function PaperCard({ paper }: { paper: PaperListItem }) {
  const href = `/papers/${encodeURIComponent(paper.arxiv_id)}`;

  return (
    <article className="border-b border-gray-200 py-4">
      <h2 className="text-base font-semibold leading-snug">
        <Link href={href} className="text-gray-900 hover:text-accent no-underline">
          {paper.title}
        </Link>
      </h2>

      {paper.hook && <p className="mt-1 text-sm text-gray-700">{paper.hook}</p>}

      <p className="mt-2 text-xs text-gray-500 flex flex-wrap items-center gap-x-2 gap-y-1">
        {paper.is_featured && <span className="font-semibold text-accent">Featured</span>}
        <span>{shortAuthors(paper.authors)}</span>
        <span aria-hidden="true">·</span>
        <time dateTime={paper.submitted_date} suppressHydrationWarning>
          {timeAgo(paper.submitted_date)}
        </time>
        {paper.categories.slice(0, 3).map((category) => (
          <Link
            key={category}
            href={`/feed?category=${encodeURIComponent(category)}`}
            className="font-mono text-gray-600 bg-gray-100 px-1 rounded-sm no-underline hover:text-gray-900"
          >
            {category}
          </Link>
        ))}
      </p>

      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs">
        <VoteButton
          arxivId={paper.arxiv_id}
          initialUpCount={paper.up_count}
          initialDownCount={paper.down_count}
          initialDirection={paper.user_vote_direction}
        />
        <Link href={`${href}#comments`} className="text-gray-600 hover:text-gray-900 no-underline">
          {plural(paper.comment_count, "comment")}
        </Link>
        {paper.summary_status === "ready" && !paper.hook && (
          <Link href={href} className="text-gray-600 hover:text-gray-900 no-underline">
            Summary
          </Link>
        )}
        <a
          href={paper.pdf_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-gray-500 hover:text-gray-700"
        >
          PDF
        </a>
      </div>
    </article>
  );
}
