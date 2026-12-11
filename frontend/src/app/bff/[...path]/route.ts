import { NextResponse, type NextRequest } from "next/server";

import {
  backendUrl,
  clearSessionCookies,
  errorBody,
  resolveCredentials,
  sameOrigin,
  setSessionCookies,
} from "@/lib/server/backend";

export const dynamic = "force-dynamic";

const SAFE = new Set(["GET", "HEAD"]);
const SEGMENT = /^[A-Za-z0-9._~-]+$/;

async function handle(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  if (path.length === 0 || path.some((s) => s === "." || s === ".." || !SEGMENT.test(s))) {
    return NextResponse.json(errorBody("not_found", "Not found"), { status: 404 });
  }
  if (path[0] === "auth" && ["login", "refresh", "logout"].includes(path[1] ?? "")) {
    return NextResponse.json(errorBody("not_found", "Not found"), { status: 404 });
  }
  if (!SAFE.has(req.method) && !sameOrigin(req)) {
    return NextResponse.json(errorBody("forbidden", "Cross-site request refused"), { status: 403 });
  }

  const creds = await resolveCredentials();
  if (!creds.accessToken) {
    const res = NextResponse.json(errorBody("unauthorized", "Sign in required"), { status: 401 });
    clearSessionCookies(res);
    return res;
  }

  const target = `${backendUrl()}/api/v1/${path.join("/")}${req.nextUrl.search}`;
  const headers: Record<string, string> = { Authorization: `Bearer ${creds.accessToken}` };
  const type = req.headers.get("content-type");
  if (type) headers["Content-Type"] = type;
  const body = SAFE.has(req.method) ? undefined : await req.text();

  let upstream: Response;
  try {
    upstream = await fetch(target, { method: req.method, headers, body, cache: "no-store" });
  } catch {
    return NextResponse.json(errorBody("upstream_unavailable", "The server could not be reached"), { status: 502 });
  }

  const text = upstream.status === 204 ? null : await upstream.text();
  const res = new NextResponse(text, {
    status: upstream.status,
    headers: { "Content-Type": upstream.headers.get("content-type") ?? "application/json" },
  });
  const retry = upstream.headers.get("retry-after");
  if (retry) res.headers.set("Retry-After", retry);
  if (creds.refreshed) setSessionCookies(res, creds.refreshed);
  if (upstream.status === 401) clearSessionCookies(res);
  return res;
}

export { handle as GET, handle as POST, handle as PUT, handle as PATCH, handle as DELETE };
