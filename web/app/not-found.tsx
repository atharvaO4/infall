import Link from "next/link";
import { SiteShell } from "@/components/SiteShell";

export default function NotFound() {
  return (
    <SiteShell>
    <div className="py-12 text-center space-y-3">
      <h1 className="text-2xl font-bold tracking-tight text-ink">Page not found</h1>
      <p className="text-base text-ink-muted">
        This paper or page does not exist, or it has not been added to InFall yet.
      </p>
      <p className="text-sm">
        <Link href="/feed">Go to the feed</Link>
      </p>
    </div>
    </SiteShell>
  );
}
