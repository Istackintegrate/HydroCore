"use client";

import Link from "next/link";
import { use, useState } from "react";

import { FormModal } from "@/components/form";
import { Button, Card, Empty, ErrorNote, PageHeader, Pager, Spinner, Stat, Table } from "@/components/ui";
import { patch, post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatKobo, formatNumber, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { MATERIAL_CATEGORIES, type Material, type Movement } from "@/lib/types/material";

type Mode = "edit" | "issue" | "adjust" | "damage" | "count" | null;

export default function MaterialPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const [mode, setMode] = useState<Mode>(null);
  const [page, setPage] = useState(1);
  const m = useGet<Material>(`materials/${id}`);
  const moves = useGet<Page<Movement>>(`materials/${id}/movements`, { page, page_size: 15 });
  const done = () => { m.reload(); moves.reload(); };

  if (m.error) return <ErrorNote error={m.error} onRetry={m.reload} />;
  if (!m.data) return <Spinner />;
  const mat = m.data;
  const low = mat.balance <= mat.reorder_level;
  const u = mat.unit;

  return (
    <>
      <PageHeader title={mat.name} subtitle={`${mat.sku} · ${titleCase(mat.category)}`} actions={
        <>
          <Link href="/materials" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All materials</Link>
          {can("materials:write") ? <Button variant="secondary" onClick={() => setMode("edit")}>Edit</Button> : null}
          {can("stock:issue") ? <Button variant="secondary" onClick={() => setMode("issue")}>Issue stock</Button> : null}
          {can("stock:adjust") ? <><Button variant="secondary" onClick={() => setMode("count")}>Stock count</Button><Button variant="secondary" onClick={() => setMode("adjust")}>Adjust</Button><Button variant="secondary" onClick={() => setMode("damage")}>Write off damage</Button></> : null}
        </>
      } />
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Balance" value={`${formatNumber(mat.balance)} ${u}`} tone={low ? "red" : undefined} sub={low ? "At or below reorder level" : undefined} />
        <Stat label="Reorder level" value={`${formatNumber(mat.reorder_level)} ${u}`} />
        <Stat label="Average cost" value={formatKobo(mat.unit_cost_kobo)} sub={`per ${u}; changes only through receipts`} />
      </div>
      <Card title="Stock ledger" className="mt-6">
        {moves.error ? <ErrorNote error={moves.error} onRetry={moves.reload} /> : !moves.data ? <Spinner /> : moves.data.items.length === 0 ? <Empty>No movements yet. Receive goods against a purchase order to add stock.</Empty> : (
          <>
            <Table rows={moves.data.items} rowKey={(x) => x.id} columns={[
              { header: "When", cell: (x) => formatDateTime(x.created_at) },
              { header: "Type", cell: (x) => titleCase(x.movement_type) },
              { header: "Quantity", align: "right", cell: (x) => <span className={x.quantity < 0 ? "text-red-600" : "text-emerald-700"}>{x.quantity > 0 ? "+" : ""}{formatNumber(x.quantity)} {u}</span> },
              { header: "Reason", cell: (x) => x.reason ?? "—" },
              { header: "Expiry", cell: (x) => x.expiry_date ?? "—" },
            ]} />
            <Pager page={moves.data.page} pageSize={moves.data.page_size} total={moves.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {mode === "edit" ? <FormModal title="Edit material" onClose={() => setMode(null)} fields={[
        { name: "name", label: "Name", type: "text", required: true, initial: mat.name },
        { name: "category", label: "Category", type: "select", required: true, initial: mat.category, options: MATERIAL_CATEGORIES.map((c) => ({ value: c, label: titleCase(c) })) },
        { name: "unit", label: "Unit", type: "text", required: true, initial: mat.unit },
        { name: "reorder_level", label: "Reorder level", type: "number", min: 0, initial: String(mat.reorder_level) },
      ]} onSubmit={async (p) => { await patch(`materials/${id}`, p); done(); }} /> : null}
      {mode === "issue" ? <FormModal title="Issue stock" intro={`Balance: ${formatNumber(mat.balance)} ${u}. Issuing cannot take stock below zero.`} onClose={() => setMode(null)} fields={[
        { name: "quantity", label: `Quantity (${u})`, type: "number", required: true, min: 1 },
        { name: "reason", label: "Used for", type: "text" },
      ]} onSubmit={async (p) => { await post(`materials/${id}/issues`, { movement_type: "issue", ...p }); done(); }} /> : null}
      {mode === "damage" ? <FormModal title="Write off damaged stock" onClose={() => setMode(null)} fields={[
        { name: "quantity", label: `Quantity (${u})`, type: "number", required: true, min: 1 },
        { name: "reason", label: "What happened", type: "text", required: true },
      ]} onSubmit={async (p) => { await post(`materials/${id}/adjustments`, { movement_type: "damage", ...p }); done(); }} /> : null}
      {mode === "adjust" ? <FormModal title="Adjust stock" intro="Use a negative number to remove stock. Large adjustments are flagged to security." onClose={() => setMode(null)} fields={[
        { name: "quantity", label: `Change (${u}), e.g. 5 or -5`, type: "text", required: true },
        { name: "reason", label: "Reason", type: "text", required: true },
      ]} onSubmit={async (p) => {
        const q = Number(p.quantity);
        if (!Number.isInteger(q) || q === 0) throw new Error("Enter a non-zero whole number");
        await post(`materials/${id}/adjustments`, { movement_type: "adjustment", quantity: q, reason: p.reason }); done();
      }} /> : null}
      {mode === "count" ? <FormModal title="Record physical count" intro="The difference from the book balance is posted as an adjustment." onClose={() => setMode(null)} fields={[
        { name: "counted_quantity", label: `Counted (${u})`, type: "number", required: true, min: 0 },
        { name: "reason", label: "Note", type: "text", required: true, initial: "Periodic stock count" },
      ]} onSubmit={async (p) => { await post(`materials/${id}/stock-counts`, p); done(); }} /> : null}
    </>
  );
}
