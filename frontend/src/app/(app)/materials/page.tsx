"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, Input, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatKobo, formatNumber, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { MATERIAL_CATEGORIES, type Material } from "@/lib/types/material";

export default function MaterialsPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [low, setLow] = useState(false);
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useGet<Page<Material>>("materials", { page, page_size: 25, search, category, low_stock: low || undefined });
  const expiring = useGet<{ items: Array<{ material_id: number; name: string; expiry_date: string; quantity: number }> }>("materials/expiring", { within_days: 30 });

  return (
    <>
      <PageHeader title="Raw materials" subtitle="Stock is a ledger: balances change only through receipts, issues and adjustments." actions={can("materials:write") ? <Button onClick={() => setCreating(true)}>Register material</Button> : null} />
      {expiring.data?.items.length ? (
        <div role="status" className="mb-4 rounded-md bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">
          {expiring.data.items.length} lot(s) expire within 30 days: {expiring.data.items.slice(0, 3).map((e) => `${e.name} (${e.expiry_date})`).join(", ")}{expiring.data.items.length > 3 ? "…" : ""}
        </div>
      ) : null}
      <Card>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <Input aria-label="Search materials" className="max-w-xs" placeholder="Search by name…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <Select aria-label="Category" className="max-w-[12rem]" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}>
            <option value="">All categories</option>
            {MATERIAL_CATEGORIES.map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}
          </Select>
          <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={low} onChange={(e) => { setLow(e.target.checked); setPage(1); }} /> Low stock only</label>
        </div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No materials found.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(m) => m.id} onRowClick={(m) => router.push(`/materials/${m.id}`)} columns={[
              { header: "SKU", cell: (m) => m.sku },
              { header: "Name", cell: (m) => <span className="font-medium text-slate-900">{m.name}</span> },
              { header: "Category", cell: (m) => titleCase(m.category) },
              { header: "Balance", align: "right", cell: (m) => <span className={m.balance <= m.reorder_level ? "font-medium text-red-600" : ""}>{formatNumber(m.balance)} {m.unit}</span> },
              { header: "Reorder at", align: "right", cell: (m) => formatNumber(m.reorder_level) },
              { header: "Avg cost", align: "right", cell: (m) => formatKobo(m.unit_cost_kobo) },
              { header: "", cell: (m) => (m.balance <= m.reorder_level ? <Badge tone="red">Reorder</Badge> : null) },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating ? (
        <FormModal title="Register raw material" onClose={() => setCreating(false)}
          fields={[
            { name: "sku", label: "SKU", type: "text", required: true, hint: "Letters, digits, dot, dash, underscore" },
            { name: "name", label: "Name", type: "text", required: true },
            { name: "category", label: "Category", type: "select", required: true, options: MATERIAL_CATEGORIES.map((c) => ({ value: c, label: titleCase(c) })) },
            { name: "unit", label: "Unit", type: "text", required: true, hint: "e.g. roll, kg, litre. All quantities use this unit." },
            { name: "reorder_level", label: "Reorder level", type: "number", min: 0 },
          ]}
          onSubmit={async (p) => { const m = await post<Material>("materials", p); reload(); router.push(`/materials/${m.id}`); }} />
      ) : null}
    </>
  );
}
