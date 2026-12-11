"use client";

import { useState, type FormEvent } from "react";

import { Button, Field, Input, Modal, Select } from "@/components/ui";
import { ApiError, fieldErrors, post } from "@/lib/api";
import { formatKobo, nairaToKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Opt { id: number; name: string; business_name?: string | null; price_per_bag_kobo?: number }

export function OrderForm({ onClose, onCreated }: { onClose: () => void; onCreated: (orderId: number) => void }) {
  const customers = useGet<{ items: Opt[] }>("customers", { page_size: 100 });
  const products = useGet<{ items: Opt[] }>("products");
  const [customerId, setCustomerId] = useState("");
  const [channel, setChannel] = useState("walk_in");
  const [discount, setDiscount] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<Array<{ product_id: string; qty: string }>>([{ product_id: "", qty: "" }]);
  const [error, setError] = useState<string | null>(null);
  const [fieldErr, setFieldErr] = useState<Record<string, string>>({});
  const [pending, setPending] = useState(false);

  const price = (pid: string) => products.data?.items.find((p) => String(p.id) === pid)?.price_per_bag_kobo ?? 0;
  const subtotal = lines.reduce((a, l) => a + price(l.product_id) * (Number.parseInt(l.qty, 10) || 0), 0);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setFieldErr({});
    const parsed = lines.map((l) => ({ product_id: Number(l.product_id), quantity_bags: Number(l.qty) }));
    if (parsed.some((l) => !l.product_id || !Number.isInteger(l.quantity_bags) || l.quantity_bags < 1)) {
      setError("Each line needs a product and a whole number of bags.");
      return;
    }
    if (channel !== "walk_in" && !customerId) {
      setError("Choose a customer for this channel, or use Walk-in.");
      return;
    }
    const discount_kobo = discount.trim() ? nairaToKobo(discount) : 0;
    if (discount_kobo === null) {
      setError("Discount must be an amount like 500 or 500.50.");
      return;
    }
    setPending(true);
    try {
      const o = await post<{ id: number }>("sales-orders", { channel, customer_id: customerId ? Number(customerId) : undefined, lines: parsed, discount_kobo, notes: notes.trim() || undefined });
      onCreated(o.id);
    } catch (err) {
      setFieldErr(fieldErrors(err));
      setError(err instanceof ApiError ? err.message : "Could not create the order.");
    } finally {
      setPending(false);
    }
  }

  return (
    <Modal title="New sales order" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Channel">{(id) => <Select id={id} value={channel} onChange={(e) => setChannel(e.target.value)}>{["walk_in", "retail", "wholesale", "distributor"].map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}</Select>}</Field>
          <Field label="Customer" error={fieldErr.customer_id}>{(id) => <Select id={id} value={customerId} onChange={(e) => setCustomerId(e.target.value)}><option value="">{channel === "walk_in" ? "Walk-in (no account)" : "Select…"}</option>{customers.data?.items.map((c) => <option key={c.id} value={c.id}>{c.business_name ?? c.name}</option>)}</Select>}</Field>
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-slate-700">Products</legend>
          {lines.map((l, i) => (
            <div key={i} className="flex gap-2">
              <Select aria-label={`Product, line ${i + 1}`} value={l.product_id} onChange={(e) => setLines((ls) => ls.map((x, j) => (j === i ? { ...x, product_id: e.target.value } : x)))}>
                <option value="">Select product…</option>
                {products.data?.items.map((p) => <option key={p.id} value={p.id}>{p.name} · {formatKobo(p.price_per_bag_kobo)}</option>)}
              </Select>
              <Input aria-label={`Bags, line ${i + 1}`} className="w-24" inputMode="numeric" placeholder="Bags" value={l.qty} onChange={(e) => setLines((ls) => ls.map((x, j) => (j === i ? { ...x, qty: e.target.value } : x)))} />
              {lines.length > 1 ? <Button type="button" variant="ghost" aria-label={`Remove line ${i + 1}`} onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))}>✕</Button> : null}
            </div>
          ))}
          <Button type="button" variant="secondary" onClick={() => setLines((ls) => [...ls, { product_id: "", qty: "" }])}>Add product</Button>
        </fieldset>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Discount" hint="Amount in naira (₦)">{(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value)} />}</Field>
          <div className="self-end text-right text-sm text-slate-600">List subtotal<br /><span className="text-lg font-semibold text-slate-900">{formatKobo(subtotal)}</span><br /><span className="text-xs">Customer special prices apply on save.</span></div>
        </div>
        <Field label="Notes">{(id) => <Input id={id} value={notes} onChange={(e) => setNotes(e.target.value)} />}</Field>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={pending}>{pending ? "Creating…" : "Create draft order"}</Button>
        </div>
      </form>
    </Modal>
  );
}
