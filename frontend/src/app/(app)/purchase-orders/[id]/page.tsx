"use client";

import Link from "next/link";
import { use, useState, type FormEvent } from "react";

import { StatusBadge } from "@/components/status";
import { Button, Card, ErrorNote, Field, Input, Modal, PageHeader, Spinner, Stat, Table } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatKobo, formatNumber } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Po {
  id: number; po_number: string; supplier_name: string; status: string; total_kobo: number; notes: string | null; created_by: number | null; created_at: string;
  lines: Array<{ id: number; material_id: number; material_name: string; unit: string; quantity: number; unit_cost_kobo: number; received_quantity: number }>;
  goods_receipts: Array<{ id: number; grn_number: string; total_kobo: number; created_at: string }>;
}

export default function PoPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can, user } = useAuth();
  const { data: po, error, reload } = useGet<Po>(`purchase-orders/${id}`);
  const [receiving, setReceiving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!po) return <Spinner />;
  const isCreator = po.created_by === user.id;

  async function setStatus(status: "approved" | "cancelled") {
    setActionError(null);
    try { await post(`purchase-orders/${id}/status`, { status }); reload(); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Action failed."); }
  }
  const receivable = po.status === "approved" || po.status === "partially_received";

  return (
    <>
      <PageHeader title={po.po_number} subtitle={`${po.supplier_name} · created ${formatDateTime(po.created_at)}`} actions={
        <>
          <Link href="/purchase-orders" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All purchase orders</Link>
          {po.status === "draft" && can("procurement:approve") ? (
            <>
              <Button variant="secondary" onClick={() => setStatus("cancelled")}>Cancel</Button>
              <Button onClick={() => setStatus("approved")} disabled={isCreator} title={isCreator ? "Someone other than the creator must approve" : undefined}>Approve</Button>
            </>
          ) : null}
          {receivable && can("procurement:receive") ? <Button onClick={() => setReceiving(true)}>Receive goods</Button> : null}
        </>
      } />
      {actionError ? <div className="mb-4"><ErrorNote error={new Error(actionError)} /></div> : null}
      {po.status === "draft" && isCreator && can("procurement:approve") ? <p className="mb-4 text-sm text-slate-600">You created this order, so a different approver is needed.</p> : null}
      <div className="grid gap-4 sm:grid-cols-3"><Stat label="Status" value={<StatusBadge status={po.status} />} /><Stat label="Total" value={formatKobo(po.total_kobo)} /></div>
      <Card title="Lines" className="mt-6">
        <Table rows={po.lines} rowKey={(l) => l.id} columns={[
          { header: "Material", cell: (l) => l.material_name },
          { header: "Ordered", align: "right", cell: (l) => `${formatNumber(l.quantity)} ${l.unit}` },
          { header: "Received", align: "right", cell: (l) => `${formatNumber(l.received_quantity)} ${l.unit}` },
          { header: "Unit cost", align: "right", cell: (l) => formatKobo(l.unit_cost_kobo) },
          { header: "Line total", align: "right", cell: (l) => formatKobo(l.unit_cost_kobo * l.quantity) },
        ]} />
      </Card>
      {po.goods_receipts.length ? <Card title="Goods received notes" className="mt-6"><Table rows={po.goods_receipts} rowKey={(g) => g.id} columns={[{ header: "GRN", cell: (g) => g.grn_number }, { header: "Date", cell: (g) => formatDateTime(g.created_at) }, { header: "Value", align: "right", cell: (g) => formatKobo(g.total_kobo) }]} /></Card> : null}
      {receiving ? <ReceiveModal po={po} onClose={() => setReceiving(false)} onDone={reload} /> : null}
    </>
  );
}

function ReceiveModal({ po, onClose, onDone }: { po: Po; onClose: () => void; onDone: () => void }) {
  const open = po.lines.filter((l) => l.received_quantity < l.quantity);
  const [qty, setQty] = useState<Record<number, string>>({});
  const [expiry, setExpiry] = useState<Record<number, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const lines = open.filter((l) => (qty[l.material_id] ?? "").trim() !== "").map((l) => ({ material_id: l.material_id, quantity: Number(qty[l.material_id]), expiry_date: expiry[l.material_id] || undefined }));
    if (!lines.length) return setError("Enter the quantity received for at least one line.");
    if (lines.some((l) => !Number.isInteger(l.quantity) || l.quantity < 1)) return setError("Quantities must be whole numbers above zero.");
    setPending(true);
    try { await post(`purchase-orders/${po.id}/receipts`, { lines }); onDone(); onClose(); } catch (err) { setError(err instanceof ApiError ? err.message : "Could not record the receipt."); } finally { setPending(false); }
  }
  return (
    <Modal title="Receive goods" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
        <p className="text-sm text-slate-600">Stock and average cost update when you save. You cannot receive more than was ordered.</p>
        {open.map((l) => (
          <div key={l.id} className="grid grid-cols-[1fr_6rem_9rem] items-end gap-2">
            <div className="text-sm"><p className="font-medium">{l.material_name}</p><p className="text-xs text-slate-500">Outstanding {formatNumber(l.quantity - l.received_quantity)} {l.unit}</p></div>
            <Field label="Qty">{(i) => <Input id={i} inputMode="numeric" value={qty[l.material_id] ?? ""} onChange={(e) => setQty((s) => ({ ...s, [l.material_id]: e.target.value }))} />}</Field>
            <Field label="Expiry">{(i) => <Input id={i} type="date" value={expiry[l.material_id] ?? ""} onChange={(e) => setExpiry((s) => ({ ...s, [l.material_id]: e.target.value }))} />}</Field>
          </div>
        ))}
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Record receipt"}</Button></div>
      </form>
    </Modal>
  );
}
