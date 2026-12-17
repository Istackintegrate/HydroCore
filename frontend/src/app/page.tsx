import Link from "next/link";

import { Logo } from "@/components/logo";
import { StockPanel } from "@/components/stock-panel";

const CONTACT = "mailto:isahstack@gmail.com?subject=Stokvia";

const FEATURES = [
  { title: "Stock and materials", body: "Track raw materials and finished goods with reorder levels, and get an alert before a shelf runs empty." },
  { title: "Purchasing", body: "Raise a purchase order, have someone else approve it, then receive stock against it." },
  { title: "Production", body: "Record each batch, see what it used, and hold the output until quality checks pass." },
  { title: "Sales and invoices", body: "Take orders, issue invoices, record payments and track deliveries, all in naira." },
  { title: "Expenses and balances", body: "Keep money next to stock, so you can see who owes you and what you owe." },
  { title: "People and access", body: "Give each staff member only the screens they need, with two-step sign-in and a record of every change." },
];

export default function Home() {
  return (
    <div className="bg-white text-slate-900">
      <header className="absolute inset-x-0 top-0 z-10">
        <div className="mx-auto flex h-20 max-w-6xl items-center justify-between px-5">
          <Logo />
          <nav aria-label="Primary" className="flex items-center gap-2 text-sm font-medium">
            <a href="#features" className="hidden rounded-lg px-3 py-2 text-slate-600 hover:text-slate-900 sm:block">Features</a>
            <a href="#control" className="hidden rounded-lg px-3 py-2 text-slate-600 hover:text-slate-900 sm:block">Control</a>
            <Link href="/login" className="rounded-lg bg-brand-950 px-4 py-2 text-white shadow-sm transition hover:bg-brand-800">Sign in</Link>
          </nav>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden bg-[#f5f7fb] pb-20 pt-32 sm:pt-40">
          <div aria-hidden="true" className="pointer-events-none absolute -right-40 top-10 h-[34rem] w-[34rem] rounded-full bg-brand-100/70 blur-3xl" />
          <div className="relative mx-auto grid max-w-6xl items-center gap-14 px-5 lg:grid-cols-[1.05fr_1fr]">
            <div>
              <h1 className="text-5xl font-bold leading-[1.02] text-brand-950 sm:text-6xl lg:text-7xl">
                Know what is on your shelf before a customer asks.
              </h1>
              <p className="mt-6 max-w-lg text-lg leading-relaxed text-slate-600">
                Stokvia keeps your stock, purchasing, production and sales in one place, and records who changed what, so the numbers on screen match the shelf.
              </p>
              <div className="mt-9 flex flex-wrap gap-3">
                <Link href="/login" className="rounded-xl bg-brand-600 px-6 py-3.5 text-base font-semibold text-white shadow-lg shadow-brand-600/30 transition hover:bg-brand-700">Sign in</Link>
                <a href={CONTACT} className="rounded-xl bg-white px-6 py-3.5 text-base font-semibold text-brand-950 ring-1 ring-slate-300 transition hover:bg-slate-50">Talk to us</a>
              </div>
            </div>
            <div className="mx-auto w-full max-w-md lg:max-w-none">
              <StockPanel />
            </div>
          </div>
        </section>

        <section id="features" className="mx-auto max-w-6xl px-5 py-24">
          <div className="grid gap-12 lg:grid-cols-[0.8fr_1.2fr]">
            <div className="lg:sticky lg:top-24 lg:self-start">
              <h2 className="text-4xl font-bold leading-tight text-brand-950 sm:text-5xl">One system for the whole stockroom.</h2>
              <p className="mt-5 max-w-sm text-lg leading-relaxed text-slate-600">Built for businesses that make, store and sell physical goods, and are tired of reconciling notebooks and spreadsheets.</p>
            </div>
            <dl className="grid gap-x-10 gap-y-9 sm:grid-cols-2">
              {FEATURES.map((f) => (
                <div key={f.title} className="border-t-2 border-brand-950 pt-4">
                  <dt className="font-display text-xl font-semibold text-brand-950">{f.title}</dt>
                  <dd className="mt-2 leading-relaxed text-slate-600">{f.body}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section id="control" className="bg-brand-950 py-24 text-white">
          <div className="mx-auto grid max-w-6xl items-center gap-14 px-5 lg:grid-cols-2">
            <div>
              <h2 className="text-4xl font-bold leading-tight sm:text-5xl">The person who raises an order cannot approve it.</h2>
              <p className="mt-5 max-w-md text-lg leading-relaxed text-brand-200">Stokvia separates duties by design, so one mistake, or one dishonest day, cannot quietly move your stock or your money.</p>
            </div>
            <ul className="space-y-4">
              {[
                ["Roles that fit your team", "Storekeepers, accountants, supervisors and owners each see their own screens."],
                ["Two-step sign-in", "Staff can protect their accounts with an authenticator app."],
                ["A trail for every change", "See who did what, and when, on stock, orders, invoices and payments."],
              ].map(([t, b]) => (
                <li key={t} className="rounded-2xl bg-white/5 p-5 ring-1 ring-white/10">
                  <p className="font-display text-lg font-semibold">{t}</p>
                  <p className="mt-1 text-brand-200">{b}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 py-24">
          <div className="flex flex-col items-start justify-between gap-8 rounded-3xl bg-brand-600 p-10 text-white sm:p-14 lg:flex-row lg:items-center">
            <h2 className="max-w-xl text-3xl font-bold leading-tight sm:text-4xl">See Stokvia running on your own stock.</h2>
            <a href={CONTACT} className="rounded-xl bg-white px-7 py-3.5 text-base font-semibold text-brand-700 shadow-lg transition hover:bg-brand-50">Talk to us</a>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 py-10">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-4 px-5 text-sm text-slate-500 sm:flex-row sm:items-center">
          <Logo size={26} />
          <p>Stokvia is made by Istack Integrated Solutions Ltd., Katsina, Nigeria.</p>
        </div>
      </footer>
    </div>
  );
}
