import Link from "next/link";
import { getCurrentUser } from "@/lib/server-api";
import { NavLinks } from "./NavLinks";
import { StreakBadge } from "./StreakBadge";
import { UserNav } from "./UserNav";

/** Site header. Server-rendered, so the signed-in state shows without a loading flash. */
export async function Header() {
  const user = await getCurrentUser();

  return (
    <header className="py-6 mb-4 flex flex-wrap items-center gap-x-8 gap-y-4">
      <Link
        href="/feed"
        className="flex items-center gap-3 text-xl font-bold tracking-tight text-ink no-underline hover:text-ink"
      >
        <span aria-hidden="true" className="w-8 h-8 rounded-full bg-gradient-to-br from-cream to-orange" />
        InFall
      </Link>
      <NavLinks signedIn={Boolean(user)} />
      <div className="ml-auto flex items-center gap-3">
        {user && <StreakBadge />}
        <UserNav user={user} />
      </div>
    </header>
  );
}
