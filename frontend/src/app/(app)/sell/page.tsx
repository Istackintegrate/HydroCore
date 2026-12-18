"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { Button, Card, Empty, ErrorNote, Field, Input, PageHeader, Select, Spinner } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { formatKobo, nairaToKobo, newIdempotencyKey } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Product { id: number; name: string; price_per_bag_kobo: number; is_active: boolean }
interface Stock { product_id: number; bags: number }
interface Customer { id: number; name: string; business_name?: string | null }
interface Order { id: number; order_number: string; total_kobo: number; invoice?: { id: number } | null }

const WAYS = [{ id: "cash", label: "Cash" }, { id: "transfer", label: "Transfer" }, { id: "pos", label: "POS" }, { id: "later", label: "Pay later" }] as const;
type Way = (typeof WAYS)[number]["id"];

/**
 * A box to type how many bags. While typing it keeps what was typed (even an empty box), and only
 * applies the number when the person leaves the box or presses Enter, so clearing it never removes the item.
 */
function QtyInput({ label, value, max, onCommit }: { label: string; value: number; max?: number; onCommit: (n: number) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  function commit() {
    if (draft === null) return;
    const n = Number.parseInt(draft, 10);
    onCommit(Number.isNaN(n) ? value : n);
    setDraft(null);
  }
  return (
    <input
      aria-label={label}
      inputMode="numeric"
      autoComplete="off"
      value={draft ?? String(value)}
      onFocus={(e) => e.currentTarget.select()}
      onChange={(e) => setDraft(e.target.value.replace(/\D/g, "").slice(0, 6))}
      onBlur={commit}
      onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }}
      title={max === undefined ? undefined : `${max} in stock`}
      className="w-14 rounded-md border-0 bg-transparent py-1 text-center text-base font-semibold text-slate-900 outline-none ring-0 focus:bg-white focus:shadow-sm focus:ring-0"
    />
  );
}

export default function SellPage() {
  const products = useGet<{ items: Product[] }>("products");
  const stock = useGet<{ items: Stock[] }>("inventory/finished-goods"); // not everyone may see stock: then no counts
  const customers = useGet<{ items: Customer[] }>("customers", { page_size: 100 });
  const [cart, setCart] = useState<Record<number, number>>({});
  const [customerId, setCustomerId] = useState("");
  const [way, setWay] = useState<Way>("cash");
  const [discount, setDiscount] = useState("");
  const [showDiscount, setShowDiscount] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<(Order & { paid: boolean }) | null>(null);

  const bags = useMemo(() => {
    const m = new Map<number, number>();
    for (const s of stock.data?.items ?? []) m.set(s.product_id, (m.get(s.product_id) ?? 0) + s.bags);
    return stock.error ? null : m;
  }, [stock.data, stock.error]);
  const list = products.data?.items.filter((p) => p.is_active) ?? [];
  const qtyOf = (id: number) => cart[id] ?? 0;
  const lines = list.filter((p) => qtyOf(p.id) > 0);
  const subtotal = lines.reduce((a, p) => a + p.price_per_bag_kobo * qtyOf(p.id), 0);
  const off = discount.trim() ? nairaToKobo(discount) : 0;
  const discountBad = off === null || off > subtotal;
  const total = Math.max(0, subtotal - (off ?? 0));
  const count = lines.reduce((a, p) => a + qtyOf(p.id), 0);
  const needsCustomer = way === "later" && !customerId;

  function setQty(id: number, qty: number) {
    const max = bags?.get(id);
    const q = Math.max(0, max === undefined ? qty : Math.min(qty, max));
    setCart((c) => ({ ...c, [id]: q }));
    setError(null);
  }

  async function sell() {
    setBusy(true);
    setError(null);
    let order: Order | null = null;
    try {
      order = await post<Order>("sales-orders", {
        channel: customerId ? "retail" : "walk_in", customer_id: customerId ? Number(customerId) : undefined,
        lines: lines.map((p) => ({ product_id: p.id, quantity_bags: qtyOf(p.id) })), discount_kobo: off ?? 0,
      });
      const pay = way === "later" ? null : { amount_kobo: order.total_kobo, method: way, idempotency_key: newIdempotencyKey() };
      const confirmed = await post<Order>(`sales-orders/${order.id}/confirm`, pay ? { payment: pay } : {});
      setDone({ ...order, invoice: confirmed.invoice ?? null, paid: way !== "later" });
      setCart({});
      setDiscount("");
      setShowDiscount(false);
      stock.reload();
    } catch (e) {
      if (order) { try { await post(`sales-orders/${order.id}/cancel`); } catch { /* the draft stays visible under Sales orders */ } }
      setError(e instanceof ApiError ? e.message : "The sale did not go through. Nothing was recorded.");
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <>
        <PageHeader title="Sell" />
        <Card>
          <div className="py-6 text-center">
            <p className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-full bg-emerald-100 text-2xl text-emerald-700" aria-hidden="true">✓</p>
            <h2 className="text-lg font-semibold text-slate-900">Sale complete</h2>
            <p className="mt-1 text-2xl font-semibold text-slate-900">{formatKobo(done.total_kobo)}</p>
            <p className="mt-1 text-sm text-slate-600">{done.order_number}{done.paid ? " · paid" : " · to be paid later, added to the customer's debt"}</p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              <Button onClick={() => setDone(null)} autoFocus>Sell again</Button>
              {done.invoice ? <Link href={`/invoices/${done.invoice.id}`} className="rounded-lg bg-white px-3 py-2 text-sm font-medium text-slate-800 shadow-sm ring-1 ring-slate-300 hover:bg-slate-50">View invoice</Link> : null}
              <Link href={`/sales-orders/${done.id}`} className="rounded-lg bg-white px-3 py-2 text-sm font-medium text-slate-800 shadow-sm ring-1 ring-slate-300 hover:bg-slate-50">See the order</Link>
            </div>
          </div>
        </Card>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Sell" subtitle="Tap a product to add it. Choose how they paid. Done." />
      {products.error ? <ErrorNote error={products.error} onRetry={products.reload} /> : products.loading && !products.data ? <Spinner /> : !list.length ? <Empty>No products yet. Add a product first under Products.</Empty> : (
        <div className="grid gap-5 lg:grid-cols-[1fr_22rem]">
          <section aria-label="Products" className="grid grid-cols-2 content-start gap-3 sm:grid-cols-3">
            {list.map((p) => {
              const qty = qtyOf(p.id);
              const left = bags?.get(p.id);
              const out = left !== undefined && left <= 0;
              return (
                <div key={p.id} className={`rounded-xl p-3 shadow-sm ring-1 ring-slate-200 ${qty ? "bg-brand-50/60" : "bg-white"} ${out ? "opacity-60" : ""}`}>
                  <button type="button" disabled={out} onClick={() => setQty(p.id, qty + 1)} className="block w-full rounded-md text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500 disabled:cursor-not-allowed" aria-label={`Add ${p.name}`}>
                    <p className="break-words text-sm font-semibold text-slate-900">{p.name}</p>
                    <p className="mt-0.5 text-sm text-slate-700">{formatKobo(p.price_per_bag_kobo)} <span className="text-xs text-slate-500">a bag</span></p>
                    <p className={`mt-0.5 text-xs ${out ? "text-red-600" : "text-slate-500"}`}>{left === undefined ? "\u00a0" : out ? "Out of stock" : `${left} in stock`}</p>
                  </button>
                  {qty ? (
                    <div className="mt-2 flex items-center justify-between rounded-lg bg-brand-50 p-1">
                      <button type="button" aria-label={`One less ${p.name}`} onClick={() => setQty(p.id, qty - 1)} className="h-9 w-9 rounded-md bg-white text-lg font-semibold text-brand-800 shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-brand-500">−</button>
                      <QtyInput label={`Bags of ${p.name}`} value={qty} max={bags?.get(p.id)} onCommit={(n) => setQty(p.id, n)} />
                      <button type="button" aria-label={`One more ${p.name}`} onClick={() => setQty(p.id, qty + 1)} className="h-9 w-9 rounded-md bg-white text-lg font-semibold text-brand-800 shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-brand-500">+</button>
                    </div>
                  ) : (
                    <button type="button" disabled={out} onClick={() => setQty(p.id, 1)} className="mt-2 w-full rounded-lg bg-brand-600 py-2 text-sm font-medium text-white outline-none hover:bg-brand-700 focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 disabled:bg-slate-300">Add</button>
                  )}
                </div>
              );
            })}
          </section>

          <aside aria-label="This sale" className="h-fit rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200 lg:sticky lg:top-20">
            <h2 className="text-sm font-semibold text-slate-800">This sale</h2>
            {lines.length ? (
              <ul className="mt-2 divide-y divide-slate-100 text-sm">
                {lines.map((p) => (
                  <li key={p.id} className="flex justify-between gap-2 py-1.5"><span className="min-w-0 break-words">{qtyOf(p.id)} × {p.name}</span><span className="shrink-0 font-medium">{formatKobo(p.price_per_bag_kobo * qtyOf(p.id))}</span></li>
                ))}
              </ul>
            ) : <p className="mt-2 text-sm text-slate-500">Nothing added yet.</p>}

            <div className="mt-3">
              <Field label="Who is buying?">
                {(id) => (
                  <Select id={id} value={customerId} onChange={(e) => { setCustomerId(e.target.value); if (!e.target.value && way === "later") setWay("cash"); }}>
                    <option value="">Walk-in (no account)</option>
                    {customers.data?.items.map((c) => <option key={c.id} value={c.id}>{c.business_name ?? c.name}</option>)}
                  </Select>
                )}
              </Field>
            </div>
            <fieldset className="mt-3">
              <legend className="mb-1 text-sm font-medium text-slate-700">How did they pay?</legend>
              <div className="grid grid-cols-2 gap-2">
                {WAYS.map((w) => {
                  const off = w.id === "later" && !customerId;
                  return (
                    <button key={w.id} type="button" disabled={off} aria-pressed={way === w.id} onClick={() => setWay(w.id)}
                      title={off ? "Choose a customer to sell on credit" : undefined}
                      className={`rounded-lg px-3 py-2 text-sm font-medium ring-1 transition ${way === w.id ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50"} disabled:cursor-not-allowed disabled:opacity-40`}>
                      {w.label}
                    </button>
                  );
                })}
              </div>
              {!customerId ? <p className="mt-1 text-xs text-slate-500">To sell on credit, choose a customer above.</p> : null}
            </fieldset>

            {showDiscount ? (
              <div className="mt-3"><Field label="Discount (₦)" error={discountBad ? "Enter an amount that is not more than the total." : undefined}>{(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value.replace(/[^\d.,]/g, ""))} />}</Field></div>
            ) : lines.length ? <button type="button" onClick={() => setShowDiscount(true)} className="mt-3 text-sm text-brand-700 hover:underline">Give a discount</button> : null}

            <div className="mt-4 flex items-end justify-between border-t border-slate-100 pt-3">
              <span className="text-sm text-slate-600">{count} bag{count === 1 ? "" : "s"}</span>
              <span className="text-2xl font-semibold text-slate-900" data-testid="sell-total">{formatKobo(total)}</span>
            </div>
            {error ? <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
            <Button className="mt-3 w-full" disabled={busy || !lines.length || discountBad || needsCustomer || total <= 0} onClick={() => void sell()}>
              {busy ? "Saving…" : way === "later" ? "Record sale, pay later" : `Complete sale · ${formatKobo(total)}`}
            </Button>
            <p className="mt-2 text-center text-xs text-slate-500">A customer&apos;s special prices are applied when you save.</p>
          </aside>
        </div>
      )}
    </>
  );
}
