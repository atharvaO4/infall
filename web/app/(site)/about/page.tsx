import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "About" };

export default function AboutPage() {
  return (
    <article className="space-y-6 text-base text-ink-soft leading-relaxed">
      <h1 className="text-3xl font-bold tracking-tight text-ink">About InFall</h1>

      <p>
        Hundreds of new papers appear on arXiv every day. InFall helps you find the ones worth
        your time: a feed of new papers in AI, machine learning and language research, each with
        a short plain-language summary, and a community that votes and talks about them.
      </p>

      <section className="space-y-2">
        <h2 className="text-lg font-bold text-ink">How it works</h2>
        <ul className="list-disc pl-5 space-y-1">
          <li>New papers are collected from arXiv as they are announced.</li>
          <li>
            Any signed-in reader can ask for a summary. An AI model writes a one-line hook and a
            two-to-three sentence overview from the paper&apos;s abstract, and the result is shared
            with everyone.
          </li>
          <li>
            <strong className="text-ink">Hot</strong> ranks papers by votes, with newer papers favoured.{" "}
            <strong className="text-ink">New</strong> shows the latest submissions first.
          </li>
          <li>Upvote papers you found useful, downvote ones you didn&apos;t, and discuss them.</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-bold text-ink">About the summaries</h2>
        <p>
          Summaries are written by an AI model from the abstract only, not the full paper. They
          can be wrong or miss nuance. Always check the paper before you cite or rely on it.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-bold text-ink">Your account</h2>
        <p>
          You sign in with Google. InFall stores your Google account ID and a public username made
          from your name. Your email address is never shown to other readers. Reading the feed
          needs no account.
        </p>
      </section>

      <p className="text-xs text-ink-muted">
        Thank you to arXiv for use of its open access interoperability. InFall is not affiliated
        with arXiv.
      </p>

      <p>
        <Link href="/feed">Browse the feed →</Link>
      </p>
    </article>
  );
}
