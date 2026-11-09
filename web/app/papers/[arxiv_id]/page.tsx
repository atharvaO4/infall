import Link from "next/link";
import { notFound } from "next/navigation";
import { CommentSection } from "@/components/CommentSection";
import { SummarySection } from "@/components/SummarySection";
import { VoteButton } from "@/components/VoteButton";
import { fetchPaper } from "@/lib/api";

interface PaperDetailPageProps {
  params: {
    arxiv_id: string;
  };
}

export const revalidate = 0; // dynamic

export default async function PaperDetailPage({ params }: PaperDetailPageProps) {
  const arxivId = decodeURIComponent(params.arxiv_id);
  let paper = null;

  try {
    paper = await fetchPaper(arxivId);
  } catch (err) {
    return (
      <div className="py-8">
        <Link href="/feed" className="text-sm text-gray-500 hover:text-gray-900 no-underline">
          ← Back to feed
        </Link>
        <div role="alert" className="mt-4 border border-error bg-gray-50 text-error p-4 rounded text-sm">
          Failed to load paper details: {err instanceof Error ? err.message : String(err)}
        </div>
      </div>
    );
  }

  if (!paper) {
    notFound();
  }

  const formattedDate = new Date(paper.submitted_date).toLocaleDateString("en-US", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });

  return (
    <article className="py-2">
      <nav className="mb-6">
        <Link href="/feed" className="text-sm text-gray-500 hover:text-gray-900 no-underline">
          ← Back to feed
        </Link>
      </nav>

      <header className="border-b border-gray-200 pb-4 mb-6">
        <h1 className="text-xl font-bold leading-tight text-gray-900">
          {paper.title}
        </h1>

        <div className="mt-3 text-xs text-gray-600 space-y-1">
          <p><span className="font-semibold text-gray-700">Authors:</span> {paper.authors.join(", ")}</p>
          <p><span className="font-semibold text-gray-700">Submitted:</span> {formattedDate}</p>
          <p><span className="font-semibold text-gray-700">Categories:</span> {paper.categories.join(", ")}</p>
          <p className="font-mono text-gray-500">arXiv:{paper.arxiv_id}</p>
        </div>

        <div className="mt-4 flex items-center justify-between">
          <div className="flex items-center space-x-4 text-xs">
            <a
              href={`https://arxiv.org/abs/${paper.arxiv_id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-accent hover:text-accent-hover font-medium"
            >
              arXiv Page ↗
            </a>
            <a
              href={paper.pdf_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-accent hover:text-accent-hover font-medium"
            >
              Download PDF ↗
            </a>
          </div>
          <VoteButton
            arxivId={paper.arxiv_id}
            initialVoted={paper.user_has_voted}
            initialCount={paper.vote_count}
          />
        </div>
      </header>

      {/* Summary Section */}
      <SummarySection
        arxivId={paper.arxiv_id}
        initialStatus={paper.summary_status}
        initialHook={paper.hook}
        initialSummary={paper.summary}
        initialModel={paper.summary_model}
      />

      {/* Abstract Section */}
      <section aria-labelledby="abstract-heading" className="mb-8">
        <h2 id="abstract-heading" className="text-sm font-bold text-gray-900 uppercase tracking-wide mb-2">
          Original arXiv Abstract
        </h2>
        <p className="text-sm text-gray-700 leading-relaxed whitespace-pre-line">
          {paper.abstract}
        </p>
      </section>

      {/* Community Section: Comments */}
      <CommentSection arxivId={paper.arxiv_id} />
    </article>
  );
}
