import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { ReadingStatsView } from "@/components/ReadingStats";
import { getCurrentUser } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Your reading" };

export default async function StatsPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/feed");
  return <ReadingStatsView />;
}
