import Link from "next/link";
import type { CategoryCount, FeedSort } from "@/lib/types";

/** Build a /feed URL, dropping defaults so links stay short and canonical. */
export function feedHref(sort: FeedSort, category: string | null, offset = 0): string {
  const params = new URLSearchParams();
  if (sort !== "hot") params.set("sort", sort);
  if (category) params.set("category", category);
  if (offset > 0) params.set("offset", String(offset));
  const query = params.toString();
  return query ? `/feed?${query}` : "/feed";
}

const tab = (active: boolean) =>
  `no-underline px-2 py-1 rounded ${
    active ? "font-semibold bg-gray-100 text-gray-900" : "text-gray-600 hover:text-gray-900"
  }`;

const chip = (active: boolean) =>
  `no-underline font-mono text-xs px-2 py-1 rounded border ${
    active
      ? "border-accent bg-accent-subtle text-accent"
      : "border-gray-200 text-gray-600 hover:text-gray-900 hover:border-gray-300"
  }`;

interface FeedControlsProps {
  sort: FeedSort;
  category: string | null;
  categories: CategoryCount[];
}

export function FeedControls({ sort, category, categories }: FeedControlsProps) {
  return (
    <div className="mb-4 space-y-3">
      <nav aria-label="Sort papers" className="flex gap-2 text-sm">
        <Link href={feedHref("hot", category)} className={tab(sort === "hot")} aria-current={sort === "hot" ? "page" : undefined}>
          Hot
        </Link>
        <Link href={feedHref("new", category)} className={tab(sort === "new")} aria-current={sort === "new" ? "page" : undefined}>
          New
        </Link>
      </nav>

      {categories.length > 0 && (
        <nav aria-label="Filter by category" className="flex flex-wrap gap-2">
          <Link
            href={feedHref(sort, null)}
            className={chip(category === null)}
            aria-current={category === null ? "page" : undefined}
          >
            All
          </Link>
          {categories.map(({ category: code }) => (
            <Link
              key={code}
              href={feedHref(sort, code)}
              className={chip(category === code)}
              aria-current={category === code ? "page" : undefined}
            >
              {code}
            </Link>
          ))}
        </nav>
      )}
    </div>
  );
}
