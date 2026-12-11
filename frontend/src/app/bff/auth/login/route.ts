import { NextResponse } from "next/server";

import { backendUrl, errorBody, sameOrigin, setSessionCookies, type Tokens } from "@/lib/server/backend";

export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  if (!sameOrigin(req)) {
    return NextResponse.json(errorBody("forbidden", "Cross-site request refused"), { status: 403 });
  }
  let upstream: Response;
  try {
    upstream = await fetch(`${backendUrl()}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Forwarded-For": req.headers.get("x-forwarded-for") ?? "" },
      body: await req.text(),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(errorBody("upstream_unavailable", "The server could not be reached"), { status: 502 });
  }
  if (!upstream.ok) {
    const res = new NextResponse(await upstream.text(), {
      status: upstream.status,
      headers: { "Content-Type": "application/json" },
    });
    const retry = upstream.headers.get("retry-after");
    if (retry) res.headers.set("Retry-After", retry);
    return res;
  }
  const tokens = (await upstream.json()) as Tokens;
  const res = NextResponse.json({ ok: true });
  setSessionCookies(res, tokens);
  return res;
}
