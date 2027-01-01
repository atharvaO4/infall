import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { GelAgent } from "@/components/GelAgent";
import "@/styles/globals.css";

// Plus Jakarta Sans (SIL Open Font License, see app/fonts/OFL.txt), one variable file
// for weights 400-700, Latin subset. Committed to the repo so builds never depend on
// Google Fonts being reachable (ADR 0009).
const brandFont = localFont({
  src: "./fonts/PlusJakartaSans-latin.woff2",
  weight: "400 700",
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
        {children}
        <GelAgent />
      </body>
    </html>
  );
}
