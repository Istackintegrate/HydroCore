"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, get, setUnauthorizedHandler } from "./api";
import { Spinner } from "@/components/ui";

export interface Me {
  id: number;
  email: string;
  full_name: string;
  role: string;
  department: string | null;
  mfa_enabled: boolean;
  permissions: string[];
  session_mfa: boolean;
}

interface AuthValue {
  user: Me;
  can: (permission: string) => boolean;
  canAny: (...permissions: string[]) => boolean;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AuthValue | null>(null);

export function useAuth(): AuthValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used inside AuthProvider");
  return v;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<Me | null>(null);

  const toLogin = useCallback(() => {
    setUser(null);
    router.replace("/login");
  }, [router]);

  useEffect(() => {
    setUnauthorizedHandler(toLogin);
    return () => setUnauthorizedHandler(null);
  }, [toLogin]);

  const refresh = useCallback(async () => {
    setUser(await get<Me>("auth/me"));
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refresh().catch(() => {
      /* a 401 already redirected; other errors leave the spinner so the user can reload */
    });
  }, [refresh]);

  const value = useMemo<AuthValue | null>(() => {
    if (!user) return null;
    const set = new Set(user.permissions);
    return {
      user,
      can: (p) => set.has(p),
      canAny: (...ps) => ps.some((p) => set.has(p)),
      refresh,
      logout: async () => {
        try {
          await fetch("/bff/auth/logout", { method: "POST" });
        } finally {
          toLogin();
        }
      },
    };
  }, [user, refresh, toLogin]);

  if (!value) return <Spinner label="Loading your workspace" />;
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export { api };
