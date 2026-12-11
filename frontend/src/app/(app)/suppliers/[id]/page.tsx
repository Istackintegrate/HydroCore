"use client";

import Link from "next/link";
import { use, useState } from "react";

import { FormModal } from "@/components/form";
import { Button, Card, Empty, ErrorNote, PageHeader, Spinner, Stat, Table } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatKobo, newIdempotencyKey, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { SUPPLIER_FIELDS, type Supplier } from "@/lib/types/supplier";

interface Detail extends Supplier {
  goods_receipts: Array<{ id: number; grn_number: string; total_kobo: number; created_at: string }>;
  payments: Array<{ id: number; amount_kobo: number; method: string; reference: string | null; created_at: string }>;
}

export default function SupplierPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const { data: s, error, reload } = useGet<Detail>(`suppliers/${id}`);
  const [editing, setEditing] = useState(false);
  const [paying, setPaying] = useState(false);
  const [key, setKey] = useState("");
  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!s) return <Spinner />;
  return (
    <>
      <PageHeader title={s.name} subtitle={[s.contact_name, s.phone, s.email].filter(Boolean).join(" · ")} actions={
        <>
          <Link href="/suppliers" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All suppliers</Link>
          {can("suppliers:write") ? <Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button> : null}
          {can("supplier_payments:write") ? <Button onClick={() => { setKey(newIdempotencyKey()); setPaying(true); }}>Record payment</Button> : null}
        </>
      } />
      <div className="grid gap-4 sm:grid-cols-3"><Stat label="We owe" value={formatKobo(s.balance_kobo)} tone={s.balance_kobo > 0 ? "amber" : undefined} /></div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Goods received">
          {s.goods_receipts.length === 0 ? <Empty>Nothing received yet.</Empty> : <Table rows={s.goods_receipts} rowKey={(g) => g.id} columns={[{ header: "GRN", cell: (g) => g.grn_number }, { header: "Date", cell: (g) => formatDateTime(g.created_at) }, { header: "Value", align: "right", cell: (g) => formatKobo(g.total_kobo) }]} />}
        </Card>
        <Card title="Payments made">
          {s.payments.length === 0 ? <Empty>No payments yet.</Empty> : <Table rows={s.payments} rowKey={(p) => p.id} columns={[{ header: "Date", cell: (p) => formatDateTime(p.created_at) }, { header: "Method", cell: (p) => titleCase(p.method) }, { header: "Reference", cell: (p) => p.reference ?? "—" }, { header: "Amount", align: "right", cell: (p) => formatKobo(p.amount_kobo) }]} />}
        </Card>
      </div>
      {editing ? <FormModal title="Edit supplier" fields={SUPPLIER_FIELDS.map((f) => ({ ...f, initial: String((s as unknown as Record<string, unknown>)[f.name] ?? "") }))} onClose={() => setEditing(false)} onSubmit={async (p) => { await patch(`suppliers/${id}`, p); reload(); }} /> : null}
      {paying ? <FormModal title="Record supplier payment" intro={`Currently owed: ${formatKobo(s.balance_kobo)}`} fields={[
        { name: "amount_kobo", label: "Amount paid", type: "kobo", required: true },
        { name: "method", label: "Method", type: "select", required: true, initial: "transfer", options: ["cash", "transfer", "pos", "cheque"].map((m) => ({ value: m, label: titleCase(m) })) },
        { name: "reference", label: "Reference", type: "text" },
      ]} onClose={() => setPaying(false)} onSubmit={async (p) => { await post(`suppliers/${id}/payments`, { ...p, idempotency_key: key }); reload(); }} /> : null}
    </>
  );
}
