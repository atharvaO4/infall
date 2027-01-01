import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import Link from "next/link";
import { Header } from "@/components/Header";
import "@/styles/globals.css";

// Downloaded at build time and served from our own origin (ADR 0009).
const brandFont = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
  variable: "--font-brand",
});

export const metadata: Metadata = {
  title: {
    default: "InFall — New research, explained",
    template: "%s · InFall",
  },
  description:
    "A feed of new arXiv papers with plain-language summaries, community votes and discussion.",
};

export const viewport: Viewport = {
  themeColor: "#050d0e",
  colorScheme: "dark",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={brandFont.variable}>
      <body className="min-h-screen text-ink antialiased">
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
      </body>
    </html>
  );
}
