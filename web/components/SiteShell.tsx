import Link from "next/link";
import { Header } from "./Header";

/** Header, centered reading column and footer shared by every page except the reader. */
export function SiteShell({ children }: { children: React.ReactNode }) {
  return (
    <>
      <div className="max-w-page mx-auto px-4 sm:px-8">
        <Header />
      </div>
      <main className="max-w-content mx-auto px-4 pb-16 animate-rise">{children}</main>
      <footer className="max-w-page mx-auto px-4 sm:px-8 pb-10">
        <div className="pt-6 border-t border-line text-xs text-ink-muted flex flex-wrap justify-between gap-2">
          <span>InFall — new research, explained.</span>
          <span className="flex gap-4">
            <Link href="/about" className="text-ink-muted no-underline hover:text-ink">
              About
            </Link>
            <a
              href="https://arxiv.org"
              target="_blank"
              rel="noopener noreferrer"
              className="text-ink-muted no-underline hover:text-ink"
            >
              Papers from arXiv
            </a>
          </span>
        </div>
      </footer>
    </>
  );
}
