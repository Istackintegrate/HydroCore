"use client";

import Link from "next/link";
import { useState } from "react";

import { Card, Empty, ErrorNote, Field, Input, PageHeader, Spinner, Stat, Table } from "@/components/ui";
import { formatDate, formatKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Summary {
  date_from: string; date_to: string; gross_sales_kobo: number; returns_credit_kobo: number; sales_revenue_kobo: number; cash_received_kobo: number; supplier_payments_kobo: number;
  expenses_kobo: number; expenses_by_category: Array<{ category: string; amount_kobo: number }>; material_cost_of_production_kobo: number; operating_profit_kobo: number;
  receivables_now_kobo: number; payables_now_kobo: number; basis: string;
}
interface Receivables { total_kobo: number; overdue_count: number; overdue_kobo: number; walk_in_outstanding_kobo: number; debtors: Array<{ customer_id: number; name: string; outstanding_kobo: number; oldest_due_date: string | null }> }

export default function FinancePage() {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const rangeOk = (!from || /^\d{4}-\d{2}-\d{2}$/.test(from)) && (!to || /^\d{4}-\d{2}-\d{2}$/.test(to)) && (!from || !to || from <= to);
  const s = useGet<Summary>("finance/summary", { date_from: from, date_to: to });
  const r = useGet<Receivables>("finance/receivables");
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <PageHeader title="Finance" subtitle="Revenue, cash, expenses and who owes what." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Field label="From">{(id) => <Input id={id} type="date" value={from} onChange={(e) => setFrom(e.target.value)} />}</Field>
        <Field label="To" error={rangeOk ? undefined : "End date must be after the start date"}>{(id) => <Input id={id} type="date" value={to} onChange={(e) => setTo(e.target.value)} />}</Field>
        <p className="pb-2 text-xs text-slate-500">Leave empty for the current month to date.</p>
      </div>
      {s.error ? <ErrorNote error={s.error} onRetry={s.reload} /> : !s.data ? <Spinner /> : (
        <>
          <p className="mb-3 text-sm text-slate-500">Period {formatDate(s.data.date_from)} to {formatDate(s.data.date_to)}</p>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Sales revenue" value={formatKobo(s.data.sales_revenue_kobo)} sub={`${formatKobo(s.data.gross_sales_kobo)} gross, ${formatKobo(s.data.returns_credit_kobo)} returned`} />
            <Stat label="Cash received" value={formatKobo(s.data.cash_received_kobo)} />
            <Stat label="Expenses" value={formatKobo(s.data.expenses_kobo)} />
            <Stat label="Raw materials used" value={formatKobo(s.data.material_cost_of_production_kobo)} />
            <Stat label="Operating profit" value={formatKobo(s.data.operating_profit_kobo)} tone={s.data.operating_profit_kobo < 0 ? "red" : undefined} />
            <Stat label="Paid to suppliers" value={formatKobo(s.data.supplier_payments_kobo)} />
            <Stat label="Receivables now" value={formatKobo(s.data.receivables_now_kobo)} />
            <Stat label="Payables now" value={formatKobo(s.data.payables_now_kobo)} />
          </div>
          <p className="mt-3 text-xs text-slate-500">{s.data.basis}</p>
          <Card title="Expenses by category" className="mt-6">{s.data.expenses_by_category.length === 0 ? <Empty>No expenses in this period.</Empty> : <Table rows={s.data.expenses_by_category} rowKey={(c) => c.category} columns={[{ header: "Category", cell: (c) => c.category }, { header: "Amount", align: "right", cell: (c) => formatKobo(c.amount_kobo) }]} />}</Card>
        </>
      )}
      <Card title="Who owes us" className="mt-6">
        {r.error ? <ErrorNote error={r.error} onRetry={r.reload} /> : !r.data ? <Spinner /> : (
          <>
            <div className="mb-4 grid gap-4 sm:grid-cols-3"><Stat label="Total owed" value={formatKobo(r.data.total_kobo)} /><Stat label="Overdue" value={formatKobo(r.data.overdue_kobo)} tone={r.data.overdue_kobo > 0 ? "red" : undefined} sub={`${r.data.overdue_count} invoice(s)`} /><Stat label="Walk-in balances" value={formatKobo(r.data.walk_in_outstanding_kobo)} /></div>
            {r.data.debtors.length === 0 ? <Empty>No customer owes anything.</Empty> : <Table rows={r.data.debtors} rowKey={(d) => d.customer_id} columns={[
              { header: "Customer", cell: (d) => <Link className="text-brand-700 hover:underline" href={`/customers/${d.customer_id}`}>{d.name}</Link> },
              { header: "Oldest unpaid due", cell: (d) => <span className={d.oldest_due_date && d.oldest_due_date < today ? "font-medium text-red-600" : ""}>{formatDate(d.oldest_due_date)}</span> },
              { header: "Owes", align: "right", cell: (d) => formatKobo(d.outstanding_kobo) },
            ]} />}
          </>
        )}
      </Card>
    </>
  );
}
