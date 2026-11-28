"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { useAuth, homeForRole } from "@/lib/auth";

export default function HomePage() {
  const { me, loading } = useAuth();
  const router = useRouter();

  React.useEffect(() => {
    if (loading) return;
    router.replace(me ? homeForRole(me.role) : "/login");
  }, [me, loading, router]);

  return (
    <main className="flex min-h-dvh items-center justify-center px-6">
      <div className="text-center">
        <p className="text-2xl font-semibold tracking-tight text-ink">ATHENA</p>
        <p className="mt-2 text-sm text-muted" role="status">
          {loading ? "Opening your workspace…" : "Redirecting…"}
        </p>
      </div>
    </main>
  );
}
