"use client";

import { useRouter, usePathname } from "next/navigation";
import * as React from "react";

import { ApiError, clearSession, fetchMe, getAccessToken, login as apiLogin } from "@/lib/api";
import type { Me, Role } from "@/lib/types";

interface AuthState {
  me: Me | null;
  loading: boolean;
  error: string | null;
  signIn: (email: string, password: string) => Promise<Me>;
  signOut: () => void;
  reload: () => Promise<void>;
  hasRole: (...roles: Role[]) => boolean;
}

const AuthContext = React.createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = React.useState<Me | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const router = useRouter();
  const pathname = usePathname();

  const load = React.useCallback(async () => {
    if (!getAccessToken()) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      const value = await fetchMe();
      setMe(value);
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearSession();
        setMe(null);
      } else {
        setError(err instanceof Error ? err.message : "Could not load your account");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void load();
  }, [load]);

  React.useEffect(() => {
    const handler = () => void load();
    window.addEventListener("athena:session", handler);
    return () => window.removeEventListener("athena:session", handler);
  }, [load]);

  // Route guard: send unauthenticated users to the sign-in page.
  React.useEffect(() => {
    if (loading) return;
    const isPublic = pathname === "/login" || pathname === "/register" || pathname === "/";
    if (!me && !isPublic) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [me, loading, pathname, router]);

  const signIn = React.useCallback(async (email: string, password: string) => {
    const result = await apiLogin(email, password);
    const value = await fetchMe();
    setMe(value);
    return value;
  }, []);

  const signOut = React.useCallback(() => {
    clearSession();
    setMe(null);
    router.replace("/login");
  }, [router]);

  const hasRole = React.useCallback(
    (...roles: Role[]) => (me ? roles.includes(me.role) : false),
    [me],
  );

  const value = React.useMemo<AuthState>(
    () => ({ me, loading, error, signIn, signOut, reload: load, hasRole }),
    [me, loading, error, signIn, signOut, load, hasRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = React.useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

export function homeForRole(role: Role | undefined): string {
  switch (role) {
    case "platform_admin":
      return "/platform";
    case "school_admin":
      return "/admin";
    case "teacher":
      return "/teacher";
    case "student":
      return "/student";
    default:
      return "/login";
  }
}
