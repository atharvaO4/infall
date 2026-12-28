import Link from "next/link";

export default function NotFound() {
  return (
    <div className="py-12 text-center space-y-3">
      <h1 className="text-xl font-bold text-gray-900">Page not found</h1>
      <p className="text-sm text-gray-600">
        This paper or page does not exist, or it has not been added to InFall yet.
      </p>
      <p className="text-sm">
        <Link href="/feed">Go to the feed</Link>
      </p>
    </div>
  );
}
