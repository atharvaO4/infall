"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/feed", label: "Feed", signedInOnly: false, matches: (path: string) => path === "/feed" || path.startsWith("/papers/") },
  { href: "/stats", label: "Stats", signedInOnly: true, matches: (path: string) => path === "/stats" },
  { href: "/about", label: "About", signedInOnly: false, matches: (path: string) => path === "/about" },
];

/** Main navigation. A client component only to mark the current page. */
export function NavLinks({ signedIn }: { signedIn: boolean }) {
  const pathname = usePathname() ?? "";

  return (
    <nav aria-label="Main" className="flex gap-1">
      {LINKS.filter((link) => signedIn || !link.signedInOnly).map(({ href, label, matches }) => {
        const active = matches(pathname);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`px-4 py-2 rounded-full text-sm no-underline transition-colors ${
              active
                ? "bg-surface-strong text-ink font-semibold"
                : "text-ink-muted font-medium hover:text-ink hover:bg-surface"
            }`}
          >
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
