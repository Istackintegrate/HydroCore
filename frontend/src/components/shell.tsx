"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { Logo } from "@/components/logo";
import { Badge, Button } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { formatDateTime, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { post } from "@/lib/api";
import { visibleNav } from "@/lib/nav";

interface Notification {
  id: number;
  severity: string;
  title: string;
  body: string;
  link: string | null;
  read_at: string | null;
  created_at: string;
}
interface NotificationPage {
  items: Notification[];
  unread: number;
}

function Bell() {
  const { data, reload } = useGet<NotificationPage>("notifications", { page_size: 15 });
  const [open, setOpen] = useState(false);
  const unread = data?.unread ?? 0;
  const tone = (s: string) => (s === "critical" || s === "high" ? "red" : s === "medium" ? "amber" : "slate");

  async function readAll() {
    await post("notifications/read-all");
    reload();
  }
  async function readOne(n: Notification) {
    if (!n.read_at) await post(`notifications/${n.id}/read`);
    reload();
  }

  return (
    <div className="relative">
      <button aria-label={`Notifications, ${unread} unread`} aria-expanded={open} onClick={() => { setOpen((o) => !o); if (!open) reload(); }} className="relative rounded-md p-2 text-slate-600 hover:bg-slate-100">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0" />
        </svg>
        {unread > 0 ? <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-red-600 px-1 text-center text-[10px] font-semibold text-white">{unread > 99 ? "99+" : unread}</span> : null}
      </button>
      {open ? (
        <div className="absolute right-0 z-40 mt-2 w-80 rounded-lg bg-white shadow-lg ring-1 ring-slate-200">
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
            <span className="text-sm font-semibold">Notifications</span>
            {unread > 0 ? <button onClick={readAll} className="text-xs text-brand-600 hover:underline">Mark all read</button> : null}
          </div>
          <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto">
            {data?.items.length ? (
              data.items.map((n) => (
                <li key={n.id} className={n.read_at ? "opacity-60" : ""}>
                  <button onClick={() => { void readOne(n); setOpen(false); }} className="block w-full px-3 py-2 text-left hover:bg-slate-50">
                    <div className="flex items-center gap-2">
                      <Badge tone={tone(n.severity)}>{titleCase(n.severity)}</Badge>
                      <span className="truncate text-sm font-medium text-slate-800">{n.title}</span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-slate-600">{n.body}</p>
                    <p className="mt-1 text-[11px] text-slate-400">{formatDateTime(n.created_at)}</p>
                  </button>
                </li>
              ))
            ) : (
              <li className="px-3 py-6 text-center text-sm text-slate-500">You&apos;re all caught up.</li>
            )}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { user, can, logout } = useAuth();
  const pathname = usePathname();
  const [menu, setMenu] = useState(false);
  const groups = visibleNav(can);

  const nav = (
    <nav aria-label="Main" className="space-y-5 px-3 py-4">
      {groups.map((g) => (
        <div key={g.title}>
          <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-brand-300/80">{g.title}</p>
          <ul className="mt-1 space-y-0.5">
            {g.items.map((i) => {
              const active = pathname === i.href || pathname.startsWith(`${i.href}/`);
              return (
                <li key={i.href}>
                  <Link href={i.href} onClick={() => setMenu(false)} aria-current={active ? "page" : undefined} className={`block rounded-lg px-2.5 py-1.5 text-sm transition ${active ? "bg-brand-600 font-medium text-white shadow-sm" : "text-slate-300 hover:bg-white/10 hover:text-white"}`}>
                    {i.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[16rem_1fr]">
      <aside className="hidden bg-brand-950 lg:sticky lg:top-0 lg:block lg:h-screen lg:overflow-y-auto">
        <div className="flex h-14 items-center border-b border-white/10 px-5">
          <Logo light />
        </div>
        {nav}
      </aside>
      {menu ? (
        <div className="fixed inset-0 z-40 lg:hidden" onMouseDown={(e) => e.target === e.currentTarget && setMenu(false)}>
          <div className="absolute inset-0 bg-slate-900/40" />
          <aside className="relative h-full w-64 overflow-y-auto bg-brand-950 shadow-xl">
            <div className="flex h-14 items-center border-b border-white/10 px-5">
              <Logo light />
            </div>
            {nav}
          </aside>
        </div>
      ) : null}
      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200/70 bg-white/85 px-4 backdrop-blur">
          <button className="rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden" aria-label="Open menu" onClick={() => setMenu(true)}>
            ☰
          </button>
          <div className="hidden lg:block" />
          <div className="flex items-center gap-3">
            <Bell />
            <div className="text-right leading-tight">
              <Link href="/account" className="text-sm font-medium text-slate-800 hover:underline">{user.full_name}</Link>
              <p className="text-xs text-slate-500">{titleCase(user.role)}</p>
            </div>
            <Button variant="secondary" onClick={() => void logout()}>
              Sign out
            </Button>
          </div>
        </header>
        {!user.mfa_enabled && (can("users:manage") || can("security:manage")) ? (
          <div role="status" className="bg-amber-50 px-4 py-2 text-sm text-amber-800">
            Two-factor authentication is off for your account. <Link href="/account" className="font-medium underline">Turn it on</Link> to manage staff and security.
          </div>
        ) : null}
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
