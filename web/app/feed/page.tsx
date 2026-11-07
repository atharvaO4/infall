import Link from "next/link";
import { Header } from "@/components/Header";
import { PaperCard } from "@/components/PaperCard";
import { fetchPapers } from "@/lib/api";

interface FeedPageProps {
  searchParams: {
    sort?: string;
    offset?: string;
  };
}

export const revalidate = 0; // dynamic

export default async function FeedPage({ searchParams }: FeedPageProps) {
  const sort = searchParams.sort === "new" ? "new" : "hot";
  const offset = parseInt(searchParams.offset || "0", 10) || 0;
  const limit = 25;

  let data = null;
  let errorMessage: string | null = null;

  try {
    data = await fetchPapers(sort, limit, offset);
  } catch (err) {
    errorMessage =
      err instanceof Error
        ? err.message
        : "Failed to connect to the InFall API service.";
  }

  const hasPrev = offset > 0;
  const hasNext = data ? offset + limit < data.total : false;
  const prevOffset = Math.max(0, offset - limit);
  const nextOffset = offset + limit;

  return (
    <div>
      <Header currentSort={sort} />

      {errorMessage && (
        <div
          role="alert"
          className="border border-error bg-gray-50 text-error p-4 rounded text-sm mb-6"
        >
          <p className="font-semibold">Unable to load feed</p>
          <p className="mt-1">{errorMessage}</p>
        </div>
      )}

      {data && (
        <>
          <section aria-label="Paper list">
            {data.items.length === 0 ? (
              <p className="py-8 text-center text-sm text-gray-500">
                No papers found. Seed papers with <code className="font-mono">make ingest</code>.
              </p>
            ) : (
              data.items.map((paper) => (
                <PaperCard key={paper.arxiv_id} paper={paper} />
              ))
            )}
          </section>

          {/* Pagination */}
          <nav
            aria-label="Feed pagination"
            className="mt-8 flex items-center justify-between text-sm border-t border-gray-200 pt-4"
          >
            <div>
              {hasPrev ? (
                <Link
                  href={`/feed?sort=${sort}&offset=${prevOffset}`}
                  className="text-accent hover:text-accent-hover"
                >
                  ← Newer
                </Link>
              ) : (
                <span className="text-gray-400">← Newer</span>
              )}
            </div>
            <span className="text-xs text-gray-500">
              Showing {data.items.length > 0 ? offset + 1 : 0}–
              {Math.min(offset + limit, data.total)} of {data.total}
            </span>
            <div>
              {hasNext ? (
                <Link
                  href={`/feed?sort=${sort}&offset=${nextOffset}`}
                  className="text-accent hover:text-accent-hover"
                >
                  Older →
                </Link>
              ) : (
                <span className="text-gray-400">Older →</span>
              )}
            </div>
          </nav>
        </>
      )}
    </div>
  );
}
