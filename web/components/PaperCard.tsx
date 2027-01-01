import Link from "next/link";
import { plural, shortAuthors, timeAgo } from "@/lib/format";
import type { PaperListItem } from "@/lib/types";
import { CategoryTag } from "./CategoryTag";
import { CommentIcon } from "./icons";
import { VoteButton } from "./VoteButton";

export function PaperCard({ paper }: { paper: PaperListItem }) {
  const href = `/papers/${encodeURIComponent(paper.arxiv_id)}`;

  return (
    <article className="p-6 rounded-xl bg-surface border border-line transition hover:border-line-strong hover:bg-surface-hover">
      <p className="text-xs text-ink-muted flex flex-wrap items-center gap-2">
        {paper.is_featured && (
          <span className="px-3 py-1 rounded-full border border-line-strong text-ink font-semibold">Featured</span>
        )}
        {paper.categories.slice(0, 3).map((category) => (
          <CategoryTag key={category} category={category} />
        ))}
        <time dateTime={paper.submitted_date} suppressHydrationWarning>
          {timeAgo(paper.submitted_date)}
        </time>
      </p>

      <h2 className="mt-3 text-xl font-bold tracking-tight leading-snug">
        <Link href={href} className="text-ink no-underline hover:text-cream-hover">
          {paper.title}
        </Link>
      </h2>

      <p className="mt-2 text-sm text-ink-muted">{shortAuthors(paper.authors)}</p>

      {paper.hook && <p className="mt-3 text-base text-ink-soft">{paper.hook}</p>}

      <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
        <VoteButton
          arxivId={paper.arxiv_id}
          initialUpCount={paper.up_count}
          initialDownCount={paper.down_count}
          initialDirection={paper.user_vote_direction}
        />
        <Link
          href={`${href}#comments`}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-full text-ink-muted no-underline transition-colors hover:text-ink hover:bg-surface-hover"
        >
          <CommentIcon />
          {plural(paper.comment_count, "comment")}
        </Link>
        <a
          href={paper.pdf_url}
          target="_blank"
          rel="noopener noreferrer"
          className="px-4 py-2 rounded-full text-ink-muted no-underline transition-colors hover:text-ink hover:bg-surface-hover"
        >
          PDF
        </a>
        <Link
          href={href}
          className="ml-auto px-5 py-2 rounded-full bg-cream text-cream-on font-semibold no-underline transition-colors hover:bg-cream-hover hover:text-cream-on"
        >
          {paper.summary_status === "ready" ? "Read summary" : "Open paper"}
        </Link>
      </div>
    </article>
  );
}
