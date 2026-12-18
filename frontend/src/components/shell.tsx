"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";

import { Logo, LogoMark } from "@/components/logo";
import { NavIcon } from "@/components/nav-icons";
import { Badge, Button, Modal } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { formatDateTime, titleCase } from "@/lib/format";
import { COMPANY_EVENT } from "@/lib/company";
import { useGet } from "@/lib/hooks";
import { post } from "@/lib/api";
import { canOpen, visibleNav } from "@/lib/nav";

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

/** Older notifications stored a few links that are not real pages; point them at the page that exists. */
export function resolveLink(link: string | null): string | null {
  if (!link || !link.startsWith("/") || link.startsWith("//")) return null;
  return link
    .replace(/^\/production\/batches\/(\d+)/, "/production/$1")
    .replace(/^\/security\/alerts\/(\d+)/, "/security/$1")
    .replace(/^\/equipment\/\d+.*/, "/equipment")
    .replace(/^\/invoices\/\d+.*/, "/invoices");
}

function Bell() {
  const router = useRouter();
  const box = useRef<HTMLDivElement>(null);
  const { data, reload } = useGet<NotificationPage>("notifications", { page_size: 15 });
  const [open, setOpen] = useState(false);
  const unread = data?.unread ?? 0;
  const tone = (s: string) => (s === "critical" || s === "high" ? "red" : s === "medium" ? "amber" : "slate");

  async function readAll() {
    await post("notifications/read-all");
    reload();
  }
  async function readOne(n: Notification) {
    const to = resolveLink(n.link);
    setOpen(false);
    if (to) router.push(to);
    try {
      if (!n.read_at) await post(`notifications/${n.id}/read`);
    } finally {
      reload();
    }
  }

  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("touchstart", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("touchstart", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  return (
    <div className="relative" ref={box}>
      <button aria-label={`Notifications, ${unread} unread`} aria-expanded={open} onClick={() => { setOpen((o) => !o); if (!open) reload(); }} className="relative rounded-md p-2 text-slate-600 hover:bg-slate-100">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0" />
        </svg>
        {unread > 0 ? <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-red-600 px-1 text-center text-[10px] font-semibold text-white">{unread > 99 ? "99+" : unread}</span> : null}
      </button>
      {open ? (
        <div className="absolute right-0 z-40 mt-2 w-[calc(100vw-2rem)] max-w-80 rounded-lg bg-white shadow-lg ring-1 ring-slate-200">
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
            <span className="text-sm font-semibold">Notifications</span>
            {unread > 0 ? <button onClick={readAll} className="text-xs text-brand-600 hover:underline">Mark all read</button> : null}
          </div>
          <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto">
            {data?.items.length ? (
              data.items.map((n) => (
                <li key={n.id} className={n.read_at ? "opacity-60" : ""}>
                  <button onClick={() => void readOne(n)} className="block w-full px-3 py-2 text-left hover:bg-slate-50">
                    <div className="flex items-center gap-2">
                      <Badge tone={tone(n.severity)}>{titleCase(n.severity)}</Badge>
                      <span className="truncate text-sm font-medium text-slate-800">{n.title}</span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-slate-600">{n.body}</p>
                    <p className="mt-1 text-[11px] text-slate-400">{formatDateTime(n.created_at)}{resolveLink(n.link) ? " · Tap to open" : ""}</p>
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

const COLLAPSE_KEY = "stokvia.sidebar.collapsed";
const COLLAPSE_EVENT = "stokvia:sidebar";

function subscribeCollapsed(cb: () => void) {
  window.addEventListener(COLLAPSE_EVENT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(COLLAPSE_EVENT, cb);
    window.removeEventListener("storage", cb);
  };
}
function readCollapsed() {
  try {
    return window.localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

const IDLE_MS = 30 * 60 * 1000;

/** The company logo (or, for an admin with none yet, a prompt to add one), then the person's role. */
function Identity() {
  const { user, can } = useAuth();
  const { data, reload } = useGet<{ name: string; logo: string | null }>("company");
  useEffect(() => {
    window.addEventListener(COMPANY_EVENT, reload);
    return () => window.removeEventListener(COMPANY_EVENT, reload);
  }, [reload]);
  const canBrand = can("settings:manage");
  return (
    <>
      {data?.logo ? (
        <Link href="/settings" title={data.name} aria-label={`${data.name}: company settings`} className="shrink-0 rounded-md">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={data.logo} alt="" className="h-9 w-9 rounded-md object-contain ring-1 ring-slate-200" />
        </Link>
      ) : data && canBrand ? (
        <Link href="/settings" title="Add your company logo" aria-label="Add your company logo" className="grid h-9 w-9 shrink-0 place-items-center rounded-md text-slate-400 ring-1 ring-dashed ring-slate-300 hover:text-brand-600 hover:ring-brand-400">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M12 8v8M8 12h8" /></svg>
        </Link>
      ) : null}
      <Link href="/account" title={`${user.full_name}: your account`} aria-label={`${user.full_name}, ${titleCase(user.role)}: your account`} className="text-sm font-medium text-slate-800 hover:underline">
        {titleCase(user.role)}
      </Link>
    </>
  );
}

function NoAccess() {
  return (
    <div role="alert" className="mx-auto mt-10 max-w-md rounded-xl bg-white p-6 text-center shadow-sm ring-1 ring-slate-200">
      <h1 className="text-lg font-semibold text-slate-900">You do not have access to this page</h1>
      <p className="mt-2 text-sm text-slate-600">Your role does not include it. If you need it, ask your company admin.</p>
      <Link href="/settings" className="mt-4 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">Go to my settings</Link>
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { user, can, logout } = useAuth();
  const pathname = usePathname();
  const [menu, setMenu] = useState(false);
  const [confirmOut, setConfirmOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const collapsed = useSyncExternalStore(subscribeCollapsed, readCollapsed, () => false);
  const groups = visibleNav(can);

  // Signs the person out after a long quiet spell, so a phone or shop computer left open is not left signed in.
  useEffect(() => {
    let timer = window.setTimeout(() => void logout(), IDLE_MS);
    const bump = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => void logout(), IDLE_MS);
    };
    const events = ["pointerdown", "keydown", "scroll", "touchstart"] as const;
    events.forEach((e) => window.addEventListener(e, bump, { passive: true }));
    return () => {
      window.clearTimeout(timer);
      events.forEach((e) => window.removeEventListener(e, bump));
    };
  }, [logout]);

  function toggleCollapsed() {
    try {
      window.localStorage.setItem(COLLAPSE_KEY, collapsed ? "0" : "1");
    } catch {
      /* storage unavailable: the choice just won't persist */
    }
    window.dispatchEvent(new Event(COLLAPSE_EVENT));
  }

  async function confirmSignOut() {
    setSigningOut(true);
    try {
      await logout();
    } finally {
      setSigningOut(false);
      setConfirmOut(false);
    }
  }

  const renderNav = (compact: boolean) => (
    <nav aria-label="Main" className={`space-y-5 py-4 ${compact ? "px-2" : "px-3"}`}>
      {groups.map((g, gi) => (
        <div key={g.title}>
          {compact ? (
            gi > 0 ? <div className="mx-2 mb-3 border-t border-white/10" /> : null
          ) : (
            <p className="px-2.5 text-[11px] font-medium tracking-wide text-brand-300">{g.title}</p>
          )}
          <ul className="mt-1 space-y-0.5">
            {g.items.map((i) => {
              const inside = pathname === i.href || pathname.startsWith(`${i.href}/`);
              // A more specific item (for example /platform/applications) wins over its parent (/platform).
              const active = inside && !groups.some((x) => x.items.some((o) => o.href.length > i.href.length && (pathname === o.href || pathname.startsWith(`${o.href}/`))));
              return (
                <li key={i.href}>
                  <Link
                    href={i.href}
                    onClick={() => setMenu(false)}
                    aria-current={active ? "page" : undefined}
                    title={compact ? i.label : undefined}
                    className={`flex items-center rounded-lg py-2 text-sm transition ${compact ? "justify-center px-0" : "gap-3 px-2.5"} ${active ? "bg-white/[0.14] font-medium text-white shadow-[inset_2px_0_0_0_var(--color-signal-400)]" : "text-brand-200 hover:bg-white/[0.08] hover:text-white"}`}
                  >
                    <NavIcon href={i.href} />
                    <span className={compact ? "sr-only" : ""}>{i.label}</span>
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
    <div className={`min-h-screen transition-[grid-template-columns] duration-200 lg:grid ${collapsed ? "lg:grid-cols-[4.5rem_1fr]" : "lg:grid-cols-[16rem_1fr]"}`}>
      <aside className="hidden bg-gradient-to-b from-brand-900 to-brand-800 print:!hidden lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:overflow-hidden">
        <div className={`flex h-14 shrink-0 items-center border-b border-white/10 ${collapsed ? "justify-center" : "justify-between pl-5 pr-2"}`}>
          {collapsed ? (
            <button type="button" onClick={toggleCollapsed} aria-label="Expand sidebar" aria-expanded={false} title="Expand sidebar" className="group relative rounded-md p-1.5 hover:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300">
              <LogoMark light />
              <span className="pointer-events-none absolute -right-1 top-1/2 hidden h-5 w-5 -translate-y-1/2 translate-x-full place-items-center rounded-full bg-brand-800 text-white ring-1 ring-white/30 group-hover:grid" aria-hidden="true">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="m9 6 6 6-6 6" /></svg>
              </span>
            </button>
          ) : (
            <>
              <Logo light />
              <button type="button" onClick={toggleCollapsed} aria-label="Collapse sidebar" aria-expanded title="Collapse sidebar" className="rounded-md p-2 text-brand-200 hover:bg-white/10 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <rect x="3" y="4" width="18" height="16" rx="2" />
                  <path d="M9 4v16" />
                  <path d="m16 10-2 2 2 2" />
                </svg>
              </button>
            </>
          )}
        </div>
        <div className="side-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain">{renderNav(collapsed)}</div>
      </aside>
      {menu ? (
        <div className="fixed inset-0 z-40 lg:hidden" onMouseDown={(e) => e.target === e.currentTarget && setMenu(false)}>
          <div className="absolute inset-0 bg-slate-900/40" />
          <aside className="relative flex h-full w-64 flex-col overflow-hidden bg-gradient-to-b from-brand-900 to-brand-800 shadow-xl">
            <div className="flex h-14 shrink-0 items-center border-b border-white/10 px-5">
              <Logo light />
            </div>
            <div className="side-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain">{renderNav(false)}</div>
          </aside>
        </div>
      ) : null}
      <div className="flex min-w-0 max-w-full flex-col overflow-x-clip">
        <header className="sticky top-0 z-30 flex print:hidden h-14 items-center justify-between border-b border-slate-200/70 bg-white/85 px-4 backdrop-blur">
          <div className="flex items-center gap-1">
            <button className="rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden" aria-label="Open menu" onClick={() => setMenu(true)}>
              ☰
            </button>
          </div>
          <div className="flex items-center gap-3">
            <Bell />
            <Identity />
            <Button variant="secondary" onClick={() => setConfirmOut(true)}>
              Sign out
            </Button>
          </div>
        </header>
        {!user.mfa_enabled && (can("users:manage") || can("security:manage")) ? (
          <div role="status" className="bg-amber-50 px-4 py-2 text-sm text-amber-800">
            Two-factor authentication is off for your account. <Link href="/account" className="font-medium underline">Turn it on</Link> to manage staff and security.
          </div>
        ) : null}
        <main className="mx-auto w-full min-w-0 max-w-7xl flex-1 overflow-x-clip p-4 sm:p-6">{canOpen(pathname, can) ? children : <NoAccess />}</main>
      </div>
      {confirmOut ? (
        <Modal title="Sign out?" onClose={() => (signingOut ? undefined : setConfirmOut(false))}>
          <p className="text-sm text-slate-600">You will need to sign in again to continue working.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirmOut(false)} disabled={signingOut} autoFocus>
              Cancel
            </Button>
            <Button onClick={() => void confirmSignOut()} disabled={signingOut}>
              {signingOut ? "Signing out…" : "Yes, sign out"}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
