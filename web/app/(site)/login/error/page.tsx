import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Sign-in problem" };

// Reason codes come from the API's /auth routes; unknown codes fall back to "default".
const MESSAGES: Record<string, string> = {
  denied: "You cancelled the sign-in with Google. Nothing was changed.",
  invalid_state:
    "Your sign-in link expired or was already used. Sign-in links are valid for 10 minutes.",
  invalid_request: "The sign-in response was incomplete.",
  provider_error: "Google did not complete the sign-in. Please try again in a moment.",
  not_configured: "Sign-in is not set up on this InFall server yet.",
  default: "Sign-in did not complete.",
};

export default function LoginErrorPage({ searchParams }: { searchParams: { reason?: string } }) {
  const message = MESSAGES[searchParams.reason ?? ""] ?? MESSAGES.default;
  return (
    <div className="py-12 text-center space-y-3">
      <h1 className="text-2xl font-bold tracking-tight text-ink">Could not sign you in</h1>
      <p className="text-base text-ink-muted">{message}</p>
      <p className="text-sm">
        <Link href="/feed">Back to the feed</Link>
      </p>
    </div>
  );
}
