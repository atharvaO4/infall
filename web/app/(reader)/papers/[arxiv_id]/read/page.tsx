import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Reader } from "@/components/reader/Reader";
import { getCurrentUser, getPaper } from "@/lib/server-api";

export const dynamic = "force-dynamic";

interface ReadPageProps {
  params: { arxiv_id: string };
}

export async function generateMetadata({ params }: ReadPageProps): Promise<Metadata> {
  try {
    const paper = await getPaper(decodeURIComponent(params.arxiv_id));
    return { title: paper ? `Reading: ${paper.title}` : "Paper not found" };
  } catch {
    return { title: "Reader" };
  }
}

export default async function ReadPage({ params }: ReadPageProps) {
  const arxivId = decodeURIComponent(params.arxiv_id);
  const [paper, user] = await Promise.all([getPaper(arxivId), getCurrentUser()]);
  if (!paper) notFound();
  return <Reader arxivId={paper.arxiv_id} title={paper.title} signedIn={Boolean(user)} />;
}
