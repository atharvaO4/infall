import type { Metadata } from "next";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "InFall — Research Paper Feed",
  description: "A social feed platform for research papers.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-white text-gray-900 antialiased">
        <div className="max-w-content mx-auto px-4 py-6">
          <main>{children}</main>
          <footer className="mt-12 pt-6 border-t border-gray-200 text-xs text-gray-500 text-center">
            InFall — Research Paper Platform
          </footer>
        </div>
      </body>
    </html>
  );
}
