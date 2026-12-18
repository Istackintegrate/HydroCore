"use client";

import Link from "next/link";
import { useState } from "react";

import { FormModal } from "@/components/form";
import { StatusBadge } from "@/components/status";
import { Button, Card, Empty, ErrorNote, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatKobo, newIdempotencyKey, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Invoice { id: number; invoice_number: string; customer_name: string | null; total_kobo: number; amount_paid_kobo: number; status: string; due_date: string }

export default function InvoicesPage() {
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState("");
  const [paying, setPaying] = useState<Invoice | null>(null);
  // Fresh key per dialog: retrying one submission can never record the money twice.
  const [key, setKey] = useState("");
  const { data, error, loading, reload } = useGet<Page<Invoice>>("invoices", { page, page_size: 25, status: filter === "overdue" ? "" : filter, overdue: filter === "overdue" ? true : undefined });
  const today = new Date().toISOString().slice(0, 10);

  return (
    <>
      <PageHeader title="Invoices" subtitle="Raised when an order is confirmed. Record payments against them." />
      <Card>
        <div className="mb-3 max-w-xs">
          <Select aria-label="Filter invoices" value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1); }}>
            <option value="">All invoices</option>
            <option value="overdue">Overdue</option>
            {["unpaid", "partially_paid", "paid"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
          </Select>
        </div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No invoices found.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(i) => i.id} columns={[
              { header: "Invoice", cell: (i) => <Link href={`/invoices/${i.id}`} className="font-medium text-brand-700 hover:underline">{i.invoice_number}</Link> },
              { header: "Customer", cell: (i) => i.customer_name ?? "Walk-in" },
              { header: "Due", cell: (i) => <span className={i.status !== "paid" && i.due_date < today ? "font-medium text-red-600" : ""}>{formatDate(i.due_date)}</span> },
              { header: "Total", align: "right", cell: (i) => formatKobo(i.total_kobo) },
              { header: "Paid", align: "right", cell: (i) => formatKobo(i.amount_paid_kobo) },
              { header: "Balance", align: "right", cell: (i) => formatKobo(i.total_kobo - i.amount_paid_kobo) },
              { header: "Status", cell: (i) => <StatusBadge status={i.status} /> },
              { header: "Actions", cell: (i) => (
                <div className="flex gap-2">
                  <Link href={`/invoices/${i.id}`} aria-label={`View invoice ${i.invoice_number}`} title="View invoice" className="grid h-9 w-9 place-items-center rounded-lg bg-white text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50 hover:text-brand-700">
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" /></svg>
                  </Link>
                  {can("payments:write") && i.status !== "paid" ? <button type="button" aria-label={`Record a payment for ${i.invoice_number}`} title="Record payment" onClick={() => { setKey(newIdempotencyKey()); setPaying(i); }} className="grid h-9 w-9 place-items-center rounded-lg bg-white text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50 hover:text-brand-700">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="2" y="6" width="20" height="12" rx="2" /><circle cx="12" cy="12" r="2.5" /><path d="M6 12h.01M18 12h.01" /></svg>
                    </button> : null}
                </div>
              ) },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {paying ? (
        <FormModal
          title={`Payment for ${paying.invoice_number}`}
          intro={`Balance due: ${formatKobo(paying.total_kobo - paying.amount_paid_kobo)}`}
          fields={[
            { name: "amount_kobo", label: "Amount received", type: "kobo", required: true },
            { name: "method", label: "Method", type: "select", required: true, initial: "transfer", options: ["cash", "transfer", "pos", "cheque"].map((m) => ({ value: m, label: titleCase(m) })) },
            { name: "reference", label: "Reference", type: "text" },
          ]}
          onClose={() => setPaying(null)}
          onSubmit={async (p) => { await post("payments", { ...p, invoice_id: paying.id, idempotency_key: key }); reload(); }}
        />
      ) : null}
    </>
  );
}
