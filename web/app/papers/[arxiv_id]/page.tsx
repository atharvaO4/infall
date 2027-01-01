import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CommentSection } from "@/components/CommentSection";
import { SummarySection } from "@/components/SummarySection";
import { CategoryTag } from "@/components/CategoryTag";
import { ArrowLeftIcon, ExternalIcon } from "@/components/icons";
import { VoteButton } from "@/components/VoteButton";
import { longDate } from "@/lib/format";
import { getCurrentUser, getPaper } from "@/lib/server-api";

export const dynamic = "force-dynamic";

interface PaperPageProps {
  params: { arxiv_id: string };
}

export async function generateMetadata({ params }: PaperPageProps): Promise<Metadata> {
  try {
    const paper = await getPaper(decodeURIComponent(params.arxiv_id));
    if (!paper) return { title: "Paper not found" };
    return { title: paper.title, description: paper.hook ?? paper.abstract.slice(0, 200) };
  } catch {
    return { title: "Paper" };
  }
}

export default async function PaperPage({ params }: PaperPageProps) {
  const arxivId = decodeURIComponent(params.arxiv_id);
  // Errors propagate to app/error.tsx; a missing paper renders app/not-found.tsx.
  const [paper, user] = await Promise.all([getPaper(arxivId), getCurrentUser()]);
  if (!paper) notFound();

  return (
    <article>
      <nav className="mb-6">
        <Link
          href="/feed"
          className="inline-flex items-center gap-2 px-4 py-2 -ml-4 rounded-full text-sm text-ink-muted no-underline transition-colors hover:text-ink hover:bg-surface"
        >
          <ArrowLeftIcon />
          Back to feed
        </Link>
      </nav>

      <header className="mb-8">
        <p className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
          {paper.categories.map((category) => (
            <CategoryTag key={category} category={category} />
          ))}
          <time dateTime={paper.submitted_date}>{longDate(paper.submitted_date)}</time>
        </p>

        <h1 className="mt-4 text-3xl font-bold tracking-tight leading-tight">{paper.title}</h1>
        <p className="mt-3 text-sm text-ink-muted">{paper.authors.join(", ")}</p>

        <dl className="mt-4 text-xs text-ink-muted flex flex-wrap gap-x-6 gap-y-1">
          <div className="flex gap-2">
            <dt className="font-semibold text-ink-soft">arXiv</dt>
            <dd className="font-mono">{paper.arxiv_id}</dd>
          </div>
          {paper.doi && (
            <div className="flex gap-2">
              <dt className="font-semibold text-ink-soft">DOI</dt>
              <dd className="font-mono">
                <a href={`https://doi.org/${paper.doi}`} target="_blank" rel="noopener noreferrer">
                  {paper.doi}
                </a>
              </dd>
            </div>
          )}
        </dl>

        <div className="mt-6 flex flex-wrap items-center gap-2 text-sm">
          <VoteButton
            arxivId={paper.arxiv_id}
            initialUpCount={paper.up_count}
            initialDownCount={paper.down_count}
            initialDirection={paper.user_vote_direction}
          />
          <a
            href={paper.pdf_url}
            target="_blank"
            rel="noopener noreferrer"
            className="ml-auto inline-flex items-center gap-2 px-5 py-2 rounded-full border border-line-strong text-ink font-semibold no-underline transition-colors hover:bg-surface-hover hover:text-ink"
          >
            Read the PDF
            <ExternalIcon />
          </a>
          <a
            href={`https://arxiv.org/abs/${encodeURIComponent(paper.arxiv_id)}`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 px-5 py-2 rounded-full border border-line text-ink no-underline transition-colors hover:border-line-strong hover:text-ink"
          >
            arXiv page
            <ExternalIcon />
          </a>
        </div>
      </header>

      <SummarySection
        arxivId={paper.arxiv_id}
        signedIn={user !== null}
        initialStatus={paper.summary_status}
        initialHook={paper.hook}
        initialSummary={paper.summary}
        initialModel={paper.summary_model}
      />

      <section aria-labelledby="abstract-heading" className="mb-10">
        <h2 id="abstract-heading" className="text-lg font-bold mb-3">
          Abstract
        </h2>
        <p className="text-base text-ink-soft leading-relaxed whitespace-pre-line">{paper.abstract}</p>
      </section>

      <CommentSection arxivId={paper.arxiv_id} user={user} />
    </article>
  );
}
