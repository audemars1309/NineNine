"use client";

/** Top navigation bar. Shows auth-aware actions (dashboard/logout vs. sign in). */
import Link from "next/link";
import { useRouter } from "next/navigation";

import { useAuth } from "@/lib/auth-context";
import { Wordmark } from "@/components/ui";

export function TopNav() {
  const { user, loading, logout } = useAuth();
  const router = useRouter();

  async function handleLogout() {
    await logout();
    router.push("/");
  }

  return (
    <header className="sticky top-0 z-20 border-b border-border/70 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-5">
        <Link href="/" className="text-lg">
          <Wordmark />
        </Link>
        <nav className="flex items-center gap-2 text-sm">
          {loading ? null : user ? (
            <>
              <Link
                href="/dashboard"
                className="rounded-lg px-3 py-2 text-muted transition-colors hover:text-foreground"
              >
                Dashboard
              </Link>
              <Link
                href="/knowledge-bases"
                className="rounded-lg px-3 py-2 text-muted transition-colors hover:text-foreground"
              >
                Knowledge bases
              </Link>
              <Link
                href="/evaluation"
                className="hidden rounded-lg px-3 py-2 text-muted transition-colors hover:text-foreground lg:inline"
              >
                Evaluation
              </Link>
              <Link
                href="/simulator"
                className="hidden rounded-lg px-3 py-2 text-muted transition-colors hover:text-foreground lg:inline"
              >
                Simulator
              </Link>
              <Link
                href="/models"
                className="hidden rounded-lg px-3 py-2 text-muted transition-colors hover:text-foreground lg:inline"
              >
                Models
              </Link>
              <button
                onClick={handleLogout}
                className="rounded-lg border border-border px-3 py-2 text-muted transition-colors hover:border-border-strong hover:text-foreground"
              >
                Log out
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-lg px-3 py-2 text-muted transition-colors hover:text-foreground"
              >
                Sign in
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-accent px-3.5 py-2 font-medium text-white transition-all hover:brightness-110"
              >
                Get started
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
