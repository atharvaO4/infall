import Link from "next/link";
import { getCurrentUser } from "@/lib/server-api";
import { UserNav } from "./UserNav";

/** Site header. Server-rendered, so the signed-in state shows without a loading flash. */
export async function Header() {
  const user = await getCurrentUser();

  return (
    <header className="border-b border-gray-200 pb-4 mb-6 flex items-center justify-between gap-4">
      <div className="flex items-baseline gap-3">
        <Link href="/feed" className="text-xl font-bold text-gray-900 no-underline">
          InFall
        </Link>
        <span className="text-xs text-gray-500">New research, explained</span>
      </div>
      <nav aria-label="Account" className="flex items-center gap-4 text-sm">
        <Link href="/about" className="text-gray-600 hover:text-gray-900 no-underline">
          About
        </Link>
        <UserNav user={user} />
      </nav>
    </header>
  );
}
