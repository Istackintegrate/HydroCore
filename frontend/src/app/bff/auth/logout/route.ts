import { NextResponse } from "next/server";

import { backendUrl, clearSessionCookies, errorBody, resolveCredentials, sameOrigin } from "@/lib/server/backend";

export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  if (!sameOrigin(req)) {
    return NextResponse.json(errorBody("forbidden", "Cross-site request refused"), { status: 403 });
  }
  const creds = await resolveCredentials();
  if (creds.accessToken) {
    try {
      await fetch(`${backendUrl()}/api/v1/auth/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${creds.accessToken}` },
        cache: "no-store",
      });
    } catch {
      /* the cookies are cleared either way */
    }
  }
  const res = new NextResponse(null, { status: 204 });
  clearSessionCookies(res);
  return res;
}
