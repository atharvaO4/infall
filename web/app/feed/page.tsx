import type { Metadata } from "next";
import Link from "next/link";
import { CategoryChips, SortToggle, feedHref } from "@/components/FeedControls";
import { PaperCard } from "@/components/PaperCard";
import { getCategories, getPapers } from "@/lib/server-api";
import type { FeedSort } from "@/lib/types";

const PAGE_SIZE = 25;
const CATEGORY_PATTERN = /^[A-Za-z][A-Za-z-]*(\.[A-Za-z-]+)?$/;

export const dynamic = "force-dynamic";

interface FeedPageProps {
  searchParams: { sort?: string; offset?: string; category?: string };
}

function parseParams(searchParams: FeedPageProps["searchParams"]) {
  const sort: FeedSort = searchParams.sort === "new" ? "new" : "hot";
  const offset = Math.max(0, Number.parseInt(searchParams.offset ?? "0", 10) || 0);
  const raw = searchParams.category?.trim() ?? "";
  const category = raw.length <= 32 && CATEGORY_PATTERN.test(raw) ? raw : null;
  return { sort, offset, category };
}

export function generateMetadata({ searchParams }: FeedPageProps): Metadata {
  const { sort, category } = parseParams(searchParams);
  const label = sort === "new" ? "Newest papers" : "Hot papers";
  return { title: category ? `${label} in ${category}` : label };
}

export default async function FeedPage({ searchParams }: FeedPageProps) {
  const { sort, offset, category } = parseParams(searchParams);

  const [papers, categories] = await Promise.allSettled([
    getPapers({ sort, category, limit: PAGE_SIZE, offset }),
    getCategories(),
  ]);

  const heading = category ? `${sort === "new" ? "Newest" : "Hot"} in ${category}` : sort === "new" ? "Newest papers" : "Hot papers";

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">{heading}</h1>
          <p className="mt-2 text-base text-ink-muted">
            New arXiv papers, summarized in plain language and discussed by readers.
          </p>
        </div>
        <SortToggle sort={sort} category={category} />
      </div>

      <CategoryChips
        sort={sort}
        category={category}
        categories={categories.status === "fulfilled" ? categories.value.categories : []}
      />

      {papers.status === "rejected" ? (
        <div role="alert" className="p-6 rounded-xl border border-error bg-error-subtle text-sm">
          <p className="font-semibold text-error">The feed could not be loaded.</p>
          <p className="mt-1 text-ink-soft">
            InFall&apos;s API is not responding. Please try again in a moment.
          </p>
        </div>
      ) : papers.value.items.length === 0 ? (
        <div className="py-16 px-6 rounded-xl border border-line bg-surface text-center text-sm text-ink-muted space-y-2">
          {category ? (
            <>
              <p>No papers in {category} yet.</p>
              <p>
                <Link href={feedHref(sort, null)}>Show all categories</Link>
              </p>
            </>
          ) : offset > 0 ? (
            <p>
              You have reached the end. <Link href={feedHref(sort, null)}>Back to the top</Link>
            </p>
          ) : (
            <p>No papers yet. New arXiv papers appear here once ingestion has run.</p>
          )}
        </div>
      ) : (
        <>
          <section aria-label="Papers" className="flex flex-col gap-4">
            {papers.value.items.map((paper) => (
              <PaperCard key={paper.arxiv_id} paper={paper} />
            ))}
          </section>
          <Pagination sort={sort} category={category} offset={offset} total={papers.value.total} shown={papers.value.items.length} />
        </>
      )}
    </div>
  );
}

function Pagination(props: {
  sort: FeedSort;
  category: string | null;
  offset: number;
  total: number;
  shown: number;
}) {
  const { sort, category, offset, total, shown } = props;
  const hasPrev = offset > 0;
  const hasNext = offset + PAGE_SIZE < total;
  if (!hasPrev && !hasNext) return null;

  const link = "px-5 py-2 rounded-full border border-line bg-surface text-ink no-underline transition-colors hover:border-line-strong hover:text-ink";
  const off = "px-5 py-2 rounded-full border border-line text-ink-faint";

  return (
    <nav aria-label="Pages" className="mt-8 flex items-center justify-between gap-4 text-sm">
      {hasPrev ? (
        <Link href={feedHref(sort, category, Math.max(0, offset - PAGE_SIZE))} className={link}>
          ← Previous
        </Link>
      ) : (
        <span className={off}>← Previous</span>
      )}
      <span className="text-xs text-ink-muted">
        {offset + 1}–{offset + shown} of {total}
      </span>
      {hasNext ? (
        <Link href={feedHref(sort, category, offset + PAGE_SIZE)} className={link}>
          Next →
        </Link>
      ) : (
        <span className={off}>Next →</span>
      )}
    </nav>
  );
}
