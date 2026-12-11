"use client";

import { useState } from "react";

import { FormModal } from "@/components/form";
import { Button, Card, Empty, ErrorNote, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Expense { id: number; category_name: string; amount_kobo: number; description: string; paid_to: string | null; expense_date: string }

export default function ExpensesPage() {
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [creating, setCreating] = useState(false);
  const cats = useGet<{ items: Array<{ id: number; name: string }> }>("expenses/categories");
  const { data, error, loading, reload } = useGet<Page<Expense>>("expenses", { page, page_size: 25, category_id: category });
  return (
    <>
      <PageHeader title="Expenses" subtitle="Operating costs. Equipment repairs can post here automatically." actions={can("expenses:write") ? <Button onClick={() => setCreating(true)}>Record expense</Button> : null} />
      <Card>
        <div className="mb-3 max-w-xs"><Select aria-label="Filter by category" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}><option value="">All categories</option>{cats.data?.items.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No expenses recorded.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(e) => e.id} columns={[
              { header: "Date", cell: (e) => formatDate(e.expense_date) }, { header: "Category", cell: (e) => e.category_name }, { header: "Description", cell: (e) => e.description },
              { header: "Paid to", cell: (e) => e.paid_to ?? "—" }, { header: "Amount", align: "right", cell: (e) => formatKobo(e.amount_kobo) },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating && cats.data ? <FormModal title="Record expense" onClose={() => setCreating(false)} fields={[
        { name: "category_id", label: "Category", type: "select", required: true, asNumber: true, options: cats.data.items.map((c) => ({ value: String(c.id), label: c.name })) },
        { name: "amount_kobo", label: "Amount", type: "kobo", required: true }, { name: "description", label: "Description", type: "text", required: true },
        { name: "paid_to", label: "Paid to", type: "text" }, { name: "expense_date", label: "Date", type: "date", required: true, initial: new Date().toISOString().slice(0, 10) },
      ]} onSubmit={async (p) => { await post("expenses", p); reload(); }} /> : null}
    </>
  );
}
