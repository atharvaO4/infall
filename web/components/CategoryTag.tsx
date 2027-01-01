import Link from "next/link";

/** A category code that links to the feed filtered by it. */
export function CategoryTag({ category }: { category: string }) {
  return (
    <Link
      href={`/feed?category=${encodeURIComponent(category)}`}
      className="px-3 py-1 rounded-full bg-teal-subtle text-teal font-semibold no-underline transition-colors hover:text-ink"
    >
      {category}
    </Link>
  );
}
