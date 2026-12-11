"use client";

import Link from "next/link";
import { use, useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, Spinner, Stat, Table } from "@/components/ui";
import { patch, put } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { CUSTOMER_FIELDS, type Customer } from "@/lib/types/customer";

interface Detail extends Customer {
  prices: Array<{ product_id: number; product_name: string; price_per_bag_kobo: number }>;
}
interface Statement {
  entries: Array<{ date: string; kind: string; reference: string; debit_kobo: number; credit_kobo: number; balance_kobo: number }>;
}
interface Products {
  items: Array<{ id: number; name: string; price_per_bag_kobo: number }>;
}

export default function CustomerPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const detail = useGet<Detail>(`customers/${id}`);
  const statement = useGet<Statement>(can("sales:read") ? `customers/${id}/statement` : null);
  const products = useGet<Products>(can("products:read") && can("customers:write") ? "products" : null);
  const [editing, setEditing] = useState(false);
  const [pricing, setPricing] = useState(false);

  if (detail.error) return <ErrorNote error={detail.error} onRetry={detail.reload} />;
  if (!detail.data) return <Spinner />;
  const c = detail.data;
  const editFields = CUSTOMER_FIELDS.map((f) => ({ ...f, initial: f.name === "credit_limit_kobo" ? String(c.credit_limit_kobo / 100) : String((c as unknown as Record<string, unknown>)[f.name] ?? "") }));
  const available = c.credit_limit_kobo - c.outstanding_kobo;

  return (
    <>
      <PageHeader
        title={c.business_name ?? c.name}
        subtitle={`${titleCase(c.customer_type)}${c.phone ? ` · ${c.phone}` : ""}${c.email ? ` · ${c.email}` : ""}`}
        actions={
          <>
            <Link href="/customers" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All customers</Link>
            {can("customers:write") ? <Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button> : null}
          </>
        }
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Owes" value={formatKobo(c.outstanding_kobo)} tone={c.outstanding_kobo > 0 ? "amber" : undefined} />
        <Stat label="Credit limit" value={formatKobo(c.credit_limit_kobo)} />
        <Stat label="Credit available" value={formatKobo(Math.max(available, 0))} tone={available < 0 ? "red" : undefined} />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Special prices per bag" actions={can("customers:write") && products.data ? <Button variant="secondary" onClick={() => setPricing(true)}>Set price</Button> : null}>
          {c.prices.length === 0 ? <Empty>No special prices; list prices apply.</Empty> : (
            <Table rows={c.prices} rowKey={(p) => p.product_id} columns={[{ header: "Product", cell: (p) => p.product_name }, { header: "Price", align: "right", cell: (p) => formatKobo(p.price_per_bag_kobo) }]} />
          )}
        </Card>
        <Card title="Details">
          <dl className="space-y-2 text-sm">
            <div><dt className="text-slate-500">Address</dt><dd>{c.address ?? "—"}</dd></div>
            <div><dt className="text-slate-500">Status</dt><dd>{c.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>}</dd></div>
          </dl>
        </Card>
      </div>
      {can("sales:read") ? (
        <Card title="Statement" className="mt-6">
          {statement.error ? <ErrorNote error={statement.error} onRetry={statement.reload} /> : !statement.data ? <Spinner /> : statement.data.entries.length === 0 ? <Empty>No invoices or payments yet.</Empty> : (
            <Table
              rows={statement.data.entries}
              rowKey={(e) => `${e.kind}-${e.reference}`}
              columns={[
                { header: "Date", cell: (e) => formatDate(e.date) },
                { header: "Type", cell: (e) => titleCase(e.kind) },
                { header: "Reference", cell: (e) => e.reference },
                { header: "Charged", align: "right", cell: (e) => (e.debit_kobo ? formatKobo(e.debit_kobo) : "") },
                { header: "Paid", align: "right", cell: (e) => (e.credit_kobo ? formatKobo(e.credit_kobo) : "") },
                { header: "Balance", align: "right", cell: (e) => formatKobo(e.balance_kobo) },
              ]}
            />
          )}
        </Card>
      ) : null}
      {editing ? <FormModal title="Edit customer" fields={editFields} onClose={() => setEditing(false)} onSubmit={async (p) => { await patch(`customers/${id}`, p); detail.reload(); }} /> : null}
      {pricing && products.data ? (
        <FormModal
          title="Set special price"
          fields={[
            { name: "product_id", label: "Product", type: "select", required: true, asNumber: true, options: products.data.items.map((p) => ({ value: String(p.id), label: `${p.name} (list ${formatKobo(p.price_per_bag_kobo)})` })) },
            { name: "price_per_bag_kobo", label: "Price per bag", type: "kobo", required: true },
          ]}
          onClose={() => setPricing(false)}
          onSubmit={async (p) => { await put(`customers/${id}/prices/${p.product_id}`, { price_per_bag_kobo: p.price_per_bag_kobo }); detail.reload(); }}
        />
      ) : null}
    </>
  );
}
