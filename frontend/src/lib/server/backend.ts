import "server-only";

import { cookies } from "next/headers";
import type { NextResponse } from "next/server";

export const AT_COOKIE = "hc_at";
export const RT_COOKIE = "hc_rt";
const REFRESH_DAYS = 1;

export interface Tokens {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

export function backendUrl(): string {
  const url = process.env.BACKEND_URL;
  if (!url) throw new Error("BACKEND_URL is not set");
  return url.replace(/\/+$/, "");
}

export function cookieOptions(maxAge: number) {
  return {
    httpOnly: true,
    sameSite: "strict" as const,
    // Secure by default in production; only an explicit COOKIE_SECURE=false (plain http) turns it off.
    secure: process.env.COOKIE_SECURE === "true" || (process.env.NODE_ENV === "production" && process.env.COOKIE_SECURE !== "false"),
    path: "/",
    maxAge,
  };
}

export function setSessionCookies(res: NextResponse, t: Tokens): void {
  res.cookies.set(AT_COOKIE, t.access_token, cookieOptions(Math.max(t.expires_in - 5, 1)));
  res.cookies.set(RT_COOKIE, t.refresh_token, cookieOptions(REFRESH_DAYS * 86400));
}

export function clearSessionCookies(res: NextResponse): void {
  res.cookies.set(AT_COOKIE, "", cookieOptions(0));
  res.cookies.set(RT_COOKIE, "", cookieOptions(0));
}

/**
 * Refresh tokens are single-use, and a replay revokes every session of the user. Several browser requests can
 * arrive together carrying the same stale cookie, so concurrent and just-after calls share one refresh.
 */
const inflight = new Map<string, Promise<Tokens | null>>();
const SHARE_MS = 15_000;

export function refreshTokens(refreshToken: string): Promise<Tokens | null> {
  const existing = inflight.get(refreshToken);
  if (existing) return existing;
  const p = (async () => {
    try {
      const r = await fetch(`${backendUrl()}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
        cache: "no-store",
      });
      if (!r.ok) return null;
      return (await r.json()) as Tokens;
    } catch {
      return null;
    }
  })();
  inflight.set(refreshToken, p);
  setTimeout(() => inflight.delete(refreshToken), SHARE_MS).unref?.();
  return p;
}

export interface Credentials {
  accessToken: string | null;
  refreshed: Tokens | null;
}

/** Returns a usable access token, refreshing from the refresh cookie when the access cookie has expired. */
export async function resolveCredentials(): Promise<Credentials> {
  const jar = await cookies();
  const at = jar.get(AT_COOKIE)?.value;
  if (at) return { accessToken: at, refreshed: null };
  const rt = jar.get(RT_COOKIE)?.value;
  if (!rt) return { accessToken: null, refreshed: null };
  const t = await refreshTokens(rt);
  return t ? { accessToken: t.access_token, refreshed: t } : { accessToken: null, refreshed: null };
}

export function sameOrigin(req: Request): boolean {
  const origin = req.headers.get("origin");
  if (!origin) return false;
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

export function errorBody(code: string, message: string) {
  return { error: { code, message } };
}
