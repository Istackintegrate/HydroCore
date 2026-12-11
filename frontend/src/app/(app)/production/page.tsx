"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormModal } from "@/components/form";
import { StatusBadge } from "@/components/status";
import { Button, Card, Empty, ErrorNote, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatNumber, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Batch { id: number; batch_number: string; product_name: string; production_date: string; shift: string; machine: string | null; status: string; planned_bags: number; bags_produced: number | null }

export default function ProductionPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useGet<Page<Batch>>("production/batches", { page, page_size: 25, status });
  const products = useGet<{ items: Array<{ id: number; name: string; is_active: boolean }> }>(creating ? "products" : null);
  return (
    <>
      <PageHeader title="Production batches" subtitle="Plan, run, test and approve each batch. Approval is by someone other than the supervisor." actions={can("production:write") ? <Button onClick={() => setCreating(true)}>Plan batch</Button> : null} />
      <Card>
        <div className="mb-3 max-w-xs"><Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{["planned", "in_progress", "completed", "approved", "rejected", "cancelled"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select></div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No batches yet.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(b) => b.id} onRowClick={(b) => router.push(`/production/${b.id}`)} columns={[
              { header: "Batch", cell: (b) => <span className="font-medium">{b.batch_number}</span> },
              { header: "Product", cell: (b) => b.product_name }, { header: "Date", cell: (b) => formatDate(b.production_date) }, { header: "Shift", cell: (b) => titleCase(b.shift) },
              { header: "Planned", align: "right", cell: (b) => `${formatNumber(b.planned_bags)} bags` }, { header: "Produced", align: "right", cell: (b) => (b.bags_produced === null ? "—" : `${formatNumber(b.bags_produced)} bags`) },
              { header: "Status", cell: (b) => <StatusBadge status={b.status === "completed" ? "awaiting_qc" : b.status} /> },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating && products.data ? <FormModal title="Plan production batch" onClose={() => setCreating(false)} fields={[
        { name: "product_id", label: "Product", type: "select", required: true, asNumber: true, options: products.data.items.filter((p) => p.is_active).map((p) => ({ value: String(p.id), label: p.name })) },
        { name: "planned_bags", label: "Planned bags", type: "number", required: true, min: 1 },
        { name: "shift", label: "Shift", type: "select", required: true, options: ["morning", "afternoon", "night"].map((s) => ({ value: s, label: titleCase(s) })) },
        { name: "machine", label: "Machine", type: "text" },
        { name: "production_date", label: "Production date", type: "date", hint: "Defaults to today" },
      ]} onSubmit={async (p) => { const b = await post<{ id: number }>("production/batches", p); router.push(`/production/${b.id}`); }} /> : null}
    </>
  );
}
