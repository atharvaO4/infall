import Link from "next/link";

interface HeaderProps {
  currentSort?: "hot" | "new";
}

export function Header({ currentSort }: HeaderProps) {
  return (
    <header className="border-b border-gray-200 pb-4 mb-6">
      <div className="flex items-center justify-between">
        <div className="flex items-baseline space-x-4">
          <Link href="/feed" className="text-xl font-bold text-gray-900 no-underline">
            InFall
          </Link>
          <span className="text-xs text-gray-500">Research Paper Feed</span>
        </div>
        <nav aria-label="User navigation" className="text-sm">
          <a
            href="http://localhost:8000/auth/login"
            className="text-gray-700 hover:text-gray-900 no-underline border border-gray-300 px-3 py-1 rounded"
          >
            Log in with GitHub
          </a>
        </nav>
      </div>
      <nav aria-label="Feed sorting" className="mt-4 flex space-x-4 text-sm">
        <Link
          href="/feed?sort=hot"
          className={`no-underline px-2 py-1 rounded ${
            currentSort === "hot"
              ? "font-semibold bg-gray-100 text-gray-900"
              : "text-gray-600 hover:text-gray-900"
          }`}
        >
          Hot
        </Link>
        <Link
          href="/feed?sort=new"
          className={`no-underline px-2 py-1 rounded ${
            currentSort === "new"
              ? "font-semibold bg-gray-100 text-gray-900"
              : "text-gray-600 hover:text-gray-900"
          }`}
        >
          New
        </Link>
      </nav>
    </header>
  );
}
