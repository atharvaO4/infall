import type { Metadata } from "next";
import Link from "next/link";
import { Header } from "@/components/Header";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: {
    default: "InFall — New research, explained",
    template: "%s · InFall",
  },
  description:
    "A feed of new arXiv papers with plain-language summaries, community votes and discussion.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-white text-gray-900 antialiased">
        <div className="max-w-content mx-auto px-4 py-6">
          <Header />
          <main>{children}</main>
          <footer className="mt-12 pt-6 border-t border-gray-200 text-xs text-gray-500 flex flex-wrap justify-between gap-2">
            <span>InFall — new research, explained.</span>
            <span className="flex gap-4">
              <Link href="/about" className="text-gray-500 hover:text-gray-900">
                About
              </Link>
              <a
                href="https://arxiv.org"
                target="_blank"
                rel="noopener noreferrer"
                className="text-gray-500 hover:text-gray-900"
              >
                Papers from arXiv
              </a>
            </span>
          </footer>
        </div>
      </body>
    </html>
  );
}
