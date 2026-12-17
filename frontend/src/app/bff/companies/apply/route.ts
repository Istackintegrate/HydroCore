import { NextResponse } from "next/server";

import { backendUrl, errorBody, sameOrigin } from "@/lib/server/backend";

export const dynamic = "force-dynamic";

/** Public: a company applies; nothing is created until the owner approves. No session exists yet, so nothing is attached. */
export async function POST(req: Request) {
  if (!sameOrigin(req)) {
    return NextResponse.json(errorBody("forbidden", "Cross-site request refused"), { status: 403 });
  }
  let upstream: Response;
  try {
    upstream = await fetch(`${backendUrl()}/api/v1/companies/apply`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Forwarded-For": req.headers.get("x-forwarded-for") ?? "" },
      body: await req.text(),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(errorBody("upstream_unavailable", "The server could not be reached"), { status: 502 });
  }
  const res = new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
  const retry = upstream.headers.get("retry-after");
  if (retry) res.headers.set("Retry-After", retry);
  return res;
}
