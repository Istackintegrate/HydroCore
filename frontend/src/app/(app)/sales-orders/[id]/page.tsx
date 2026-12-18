"use client";

import Link from "next/link";
import { use, useState } from "react";

import { FormModal } from "@/components/form";
import { StatusBadge } from "@/components/status";
import { Button, Card, ErrorNote, Modal, PageHeader, Spinner, Stat, Table } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, formatKobo, newIdempotencyKey, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Order {
  id: number; order_number: string; customer_id: number | null; customer_name: string | null; channel: string; status: string;
  subtotal_kobo: number; discount_kobo: number; total_kobo: number; notes: string | null; created_at: string; confirmed_at: string | null;
  lines: Array<{ id: number; product_id: number; product_name: string; quantity_bags: number; unit_price_kobo: number; line_total_kobo: number }>;
  invoice: { id: number; invoice_number: string; total_kobo: number; amount_paid_kobo: number; status: string; due_date: string } | null;
}

const METHODS = ["cash", "transfer", "pos", "cheque"].map((m) => ({ value: m, label: titleCase(m) }));

export default function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const { data: o, error, reload } = useGet<Order>(`sales-orders/${id}`);
  const [confirming, setConfirming] = useState(false);
  const [returning, setReturning] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  // One key per confirmation dialog: a retry of the same attempt can never record the money twice.
  const [key, setKey] = useState("");

  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!o) return <Spinner />;

  async function cancel() {
    setActionError(null);
    try {
      await post(`sales-orders/${id}/cancel`);
      setCancelling(false);
      reload();
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Could not cancel the order.");
    }
  }

  return (
    <>
      <PageHeader
        title={o.order_number}
        subtitle={`${o.customer_name ?? "Walk-in"} · ${titleCase(o.channel)} · created ${formatDateTime(o.created_at)}`}
        actions={
          <>
            <Link href="/sales-orders" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All orders</Link>
            {o.status === "draft" && can("sales:write") ? (
              <>
                <Button variant="secondary" onClick={() => setCancelling(true)}>Cancel order</Button>
                <Button onClick={() => { setKey(newIdempotencyKey()); setConfirming(true); }}>Confirm order</Button>
              </>
            ) : null}
            {o.status === "confirmed" && can("distribution:write") ? <Button variant="secondary" onClick={() => setReturning(true)}>Record return</Button> : null}
          </>
        }
      />
      {actionError ? <div className="mb-4"><ErrorNote error={new Error(actionError)} /></div> : null}
      <div className="grid gap-4 sm:grid-cols-4">
        <Stat label="Status" value={<StatusBadge status={o.status} />} />
        <Stat label="Subtotal" value={formatKobo(o.subtotal_kobo)} />
        <Stat label="Discount" value={formatKobo(o.discount_kobo)} />
        <Stat label="Total" value={formatKobo(o.total_kobo)} />
      </div>
      <Card title="Lines" className="mt-6">
        <Table rows={o.lines} rowKey={(l) => l.id} columns={[
          { header: "Product", cell: (l) => l.product_name },
          { header: "Bags", align: "right", cell: (l) => l.quantity_bags },
          { header: "Price per bag", align: "right", cell: (l) => formatKobo(l.unit_price_kobo) },
          { header: "Line total", align: "right", cell: (l) => formatKobo(l.line_total_kobo) },
        ]} />
      </Card>
      {o.invoice ? (
        <Card title="Invoice" className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
            <div><p className="font-medium">{o.invoice.invoice_number}</p><p className="text-slate-500">Due {formatDate(o.invoice.due_date)}</p></div>
            <div className="flex flex-wrap items-center gap-3 text-right"><div><p>Paid {formatKobo(o.invoice.amount_paid_kobo)} of {formatKobo(o.invoice.total_kobo)}</p><StatusBadge status={o.invoice.status} /></div><Link href={`/invoices/${o.invoice.id}`} className="rounded-lg bg-white px-3 py-2 text-sm font-medium text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50">View invoice</Link></div>
          </div>
        </Card>
      ) : null}
      {o.notes ? <p className="mt-4 text-sm text-slate-600">Notes: {o.notes}</p> : null}

      {confirming ? (
        <FormModal
          title="Confirm order"
          intro="Confirming checks stock and credit, removes the bags from stock and raises the invoice. Optionally record a payment received now."
          submitLabel="Confirm order"
          fields={[
            { name: "amount_kobo", label: "Payment received now", type: "kobo", hint: "Leave empty to invoice on credit." },
            { name: "method", label: "Method", type: "select", options: METHODS, initial: "cash" },
            { name: "reference", label: "Reference", type: "text" },
          ]}
          onClose={() => setConfirming(false)}
          onSubmit={async (p) => {
            const body = p.amount_kobo ? { payment: { amount_kobo: p.amount_kobo, method: p.method ?? "cash", reference: p.reference, idempotency_key: key } } : {};
            await post(`sales-orders/${id}/confirm`, body);
            reload();
          }}
        />
      ) : null}
      {returning ? (
        <FormModal
          title="Record return"
          intro="Good bags go back to stock; damaged bags are written off. The invoice is credited for the unpaid part."
          fields={[
            { name: "product_id", label: "Product", type: "select", required: true, asNumber: true, options: o.lines.map((l) => ({ value: String(l.product_id), label: l.product_name })) },
            { name: "bags", label: "Bags returned", type: "number", required: true, min: 1 },
            { name: "condition", label: "Condition", type: "select", required: true, options: [{ value: "good", label: "Good" }, { value: "damaged", label: "Damaged" }] },
            { name: "reason", label: "Reason", type: "text", required: true },
          ]}
          onClose={() => setReturning(false)}
          onSubmit={async (p) => { await post(`sales-orders/${id}/returns`, { reason: p.reason, lines: [{ product_id: p.product_id, bags: p.bags, condition: p.condition }] }); reload(); }}
        />
      ) : null}
      {cancelling ? (
        <Modal title="Cancel this draft order?" onClose={() => setCancelling(false)}>
          <p className="text-sm text-slate-600">The draft will be marked cancelled. Nothing has left stock yet.</p>
          <div className="mt-4 flex justify-end gap-2"><Button variant="secondary" onClick={() => setCancelling(false)}>Keep order</Button><Button variant="danger" onClick={cancel}>Cancel order</Button></div>
        </Modal>
      ) : null}
    </>
  );
}
