import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CommentSection } from "@/components/CommentSection";
import { SummarySection } from "@/components/SummarySection";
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
        <Link href="/feed" className="text-sm text-gray-500 hover:text-gray-900 no-underline">
          ← Back to feed
        </Link>
      </nav>

      <header className="border-b border-gray-200 pb-4 mb-6">
        <h1 className="text-xl font-bold leading-tight text-gray-900">{paper.title}</h1>

        <dl className="mt-3 text-xs text-gray-600 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          <dt className="font-semibold text-gray-700">Authors</dt>
          <dd>{paper.authors.join(", ")}</dd>
          <dt className="font-semibold text-gray-700">Submitted</dt>
          <dd>
            <time dateTime={paper.submitted_date}>{longDate(paper.submitted_date)}</time>
          </dd>
          <dt className="font-semibold text-gray-700">Categories</dt>
          <dd className="flex flex-wrap gap-2">
            {paper.categories.map((category) => (
              <Link
                key={category}
                href={`/feed?category=${encodeURIComponent(category)}`}
                className="font-mono text-gray-600 bg-gray-100 px-1 rounded-sm no-underline hover:text-gray-900"
              >
                {category}
              </Link>
            ))}
          </dd>
          <dt className="font-semibold text-gray-700">arXiv</dt>
          <dd className="font-mono">{paper.arxiv_id}</dd>
          {paper.doi && (
            <>
              <dt className="font-semibold text-gray-700">DOI</dt>
              <dd className="font-mono">
                <a href={`https://doi.org/${paper.doi}`} target="_blank" rel="noopener noreferrer">
                  {paper.doi}
                </a>
              </dd>
            </>
          )}
        </dl>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4 text-sm">
            <a href={`https://arxiv.org/abs/${encodeURIComponent(paper.arxiv_id)}`} target="_blank" rel="noopener noreferrer">
              arXiv page ↗
            </a>
            <a href={paper.pdf_url} target="_blank" rel="noopener noreferrer">
              PDF ↗
            </a>
          </div>
          <VoteButton
            arxivId={paper.arxiv_id}
            initialUpCount={paper.up_count}
            initialDownCount={paper.down_count}
            initialDirection={paper.user_vote_direction}
          />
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

      <section aria-labelledby="abstract-heading" className="mb-8">
        <h2 id="abstract-heading" className="text-sm font-bold text-gray-900 mb-2">
          Abstract
        </h2>
        <p className="text-sm text-gray-700 leading-relaxed whitespace-pre-line">{paper.abstract}</p>
      </section>

      <CommentSection arxivId={paper.arxiv_id} user={user} />
    </article>
  );
}
