import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import { GelAgent } from "@/components/GelAgent";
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
        {children}
        <GelAgent />
      </body>
    </html>
  );
}
