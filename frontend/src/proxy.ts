import { NextResponse, type NextRequest } from "next/server";

/**
 * First gate: someone with no sign-in cookies never reaches an app page. They go to the sign-in page instead of
 * seeing a loading screen. The backend still checks every request, so this only keeps the doors shut early.
 */
export function proxy(req: NextRequest) {
  if (req.cookies.has("hc_at") || req.cookies.has("hc_rt")) return NextResponse.next();
  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.search = "";
  return NextResponse.redirect(url);
}

export const config = {
  matcher: [
    "/dashboard/:path*", "/assistant/:path*", "/materials/:path*", "/suppliers/:path*", "/purchase-orders/:path*",
    "/finished-goods/:path*", "/production/:path*", "/products/:path*", "/equipment/:path*", "/sell/:path*",
    "/customers/:path*", "/sales-orders/:path*", "/invoices/:path*", "/deliveries/:path*", "/finance/:path*",
    "/expenses/:path*", "/wallet/:path*", "/payroll/:path*", "/security/:path*", "/users/:path*", "/audit/:path*",
    "/platform/:path*", "/settings/:path*", "/account/:path*",
  ],
};
