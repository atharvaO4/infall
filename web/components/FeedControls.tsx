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

const segment = (active: boolean) =>
  `px-4 py-2 rounded-full text-sm no-underline transition-colors ${
    active ? "bg-cream text-cream-on font-semibold hover:text-cream-on" : "text-ink-muted font-medium hover:text-ink"
  }`;

const chip = (active: boolean) =>
  `px-4 py-2 rounded-full text-sm border no-underline transition-colors ${
    active
      ? "border-cream bg-cream text-cream-on font-semibold hover:text-cream-on"
      : "border-line bg-surface text-ink-muted font-medium hover:text-ink hover:border-line-strong"
  }`;

/** Hot / New switch. Keeps the current category. */
export function SortToggle({ sort, category }: { sort: FeedSort; category: string | null }) {
  return (
    <nav aria-label="Sort papers" className="flex p-1 rounded-full bg-surface border border-line">
      <Link href={feedHref("hot", category)} className={segment(sort === "hot")} aria-current={sort === "hot" ? "page" : undefined}>
        Hot
      </Link>
      <Link href={feedHref("new", category)} className={segment(sort === "new")} aria-current={sort === "new" ? "page" : undefined}>
        New
      </Link>
    </nav>
  );
}

interface CategoryChipsProps {
  sort: FeedSort;
  category: string | null;
  categories: CategoryCount[];
}

/** Category filter. Renders nothing until the API has categories. */
export function CategoryChips({ sort, category, categories }: CategoryChipsProps) {
  if (categories.length === 0) return null;

  return (
    <nav aria-label="Filter by category" className="mb-6 flex flex-wrap gap-2">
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
  );
}
