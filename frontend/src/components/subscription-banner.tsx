"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useAuth } from "@/lib/auth";
import { useGet } from "@/lib/hooks";
import { days, type Subscription } from "@/lib/subscription";

/** A strip under the header while a trial is nearly over, a payment is due, or the plan has ended. Hidden otherwise. */
export function SubscriptionBanner() {
  const { can } = useAuth();
  const pathname = usePathname();
  const sub = useGet<Subscription>("subscription");
  const s = sub.data;
  if (!s || pathname.startsWith("/subscription") || pathname.startsWith("/platform")) return null;
  const admin = can("subscription:manage");
  const link = admin ? <Link href="/subscription" className="font-medium underline">{s.state === "expired" ? "Renew now" : "Choose a plan"}</Link> : <span>Ask your administrator to renew.</span>;
  if (s.state === "trial" && (s.days_left ?? 99) <= 7) {
    return <div role="status" className="bg-brand-50 px-4 py-2 text-sm text-brand-800">Your free trial ends in {days(s.days_left)}. {link}</div>;
  }
  if (s.state === "grace") {
    return <div role="status" className="bg-amber-50 px-4 py-2 text-sm text-amber-800">Your plan has ended. You have {days(s.days_left)} left to pay before the account becomes read-only. {link}</div>;
  }
  if (s.state === "restricted") {
    return <div role="alert" className="bg-red-50 px-4 py-2 text-sm text-red-800">Your account has been limited to read-only by HydroCore{s.restricted_reason ? `: ${s.restricted_reason}` : "."} Your data is safe. {link}</div>;
  }
  if (s.state === "expired") {
    return <div role="alert" className="bg-red-50 px-4 py-2 text-sm text-red-800">Your subscription has ended, so the account is read-only. Your data is safe. {link}</div>;
  }
  return null;
}
