"use client";

import { useState } from "react";

import { FormModal } from "@/components/form";
import { Button, Card, Empty, ErrorNote, PageHeader, Pager, Select, Spinner, Stat, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatKobo, formatNumber, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Stock { product_id: number; product_name: string; warehouse_id: number; warehouse_name: string; price_per_bag_kobo: number; bags: number; value_kobo: number }
interface Move { id: number; product_id: number; movement_type: string; quantity_bags: number; reason: string | null; created_at: string }

export default function FinishedGoodsPage() {
  const { can } = useAuth();
  const stock = useGet<{ items: Stock[] }>("inventory/finished-goods");
  const [page, setPage] = useState(1);
  const [type, setType] = useState("");
  const moves = useGet<Page<Move>>("inventory/finished-goods/movements", { page, page_size: 15, movement_type: type });
  const [mode, setMode] = useState<"adjust" | "damage" | "count" | null>(null);
  const done = () => { stock.reload(); moves.reload(); };
  const items = stock.data?.items ?? [];
  const productOpts = [...new Map(items.map((s) => [s.product_id, s.product_name])).entries()].map(([v, l]) => ({ value: String(v), label: l }));
  const whOpts = [...new Map(items.map((s) => [s.warehouse_id, s.warehouse_name])).entries()].map(([v, l]) => ({ value: String(v), label: l }));
  const names = new Map(items.map((s) => [s.product_id, s.product_name]));
  const common = [
    { name: "product_id", label: "Product", type: "select" as const, required: true, asNumber: true, options: productOpts },
    { name: "warehouse_id", label: "Warehouse", type: "select" as const, required: true, asNumber: true, options: whOpts, initial: whOpts[0]?.value },
  ];

  return (
    <>
      <PageHeader title="Finished goods" subtitle="Bags reach sellable stock only after a quality officer approves the batch." actions={can("stock:adjust") ? <><Button variant="secondary" onClick={() => setMode("count")}>Stock count</Button><Button variant="secondary" onClick={() => setMode("adjust")}>Adjust</Button><Button variant="secondary" onClick={() => setMode("damage")}>Write off damage</Button></> : null} />
      {stock.error ? <ErrorNote error={stock.error} onRetry={stock.reload} /> : !stock.data ? <Spinner /> : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label="Total bags" value={formatNumber(items.reduce((a, s) => a + Math.max(s.bags, 0), 0))} />
            <Stat label="Value at list price" value={formatKobo(items.reduce((a, s) => a + s.value_kobo, 0))} />
          </div>
          <Card title="Stock by product and warehouse" className="mt-6">
            {items.length === 0 ? <Empty>No stock yet. Approve a production batch to add bags.</Empty> : <Table rows={items} rowKey={(s) => `${s.product_id}-${s.warehouse_id}`} columns={[
              { header: "Product", cell: (s) => s.product_name }, { header: "Warehouse", cell: (s) => s.warehouse_name },
              { header: "Bags", align: "right", cell: (s) => formatNumber(s.bags) }, { header: "List price", align: "right", cell: (s) => formatKobo(s.price_per_bag_kobo) }, { header: "Value", align: "right", cell: (s) => formatKobo(s.value_kobo) },
            ]} />}
          </Card>
        </>
      )}
      <Card title="Movements" className="mt-6" actions={<Select aria-label="Movement type" className="w-40" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}><option value="">All types</option>{["production", "sale", "return", "adjustment", "damage"].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</Select>}>
        {moves.error ? <ErrorNote error={moves.error} onRetry={moves.reload} /> : !moves.data ? <Spinner /> : moves.data.items.length === 0 ? <Empty>No movements.</Empty> : (
          <>
            <Table rows={moves.data.items} rowKey={(m) => m.id} columns={[
              { header: "When", cell: (m) => formatDateTime(m.created_at) }, { header: "Product", cell: (m) => names.get(m.product_id) ?? `#${m.product_id}` }, { header: "Type", cell: (m) => titleCase(m.movement_type) },
              { header: "Bags", align: "right", cell: (m) => <span className={m.quantity_bags < 0 ? "text-red-600" : "text-emerald-700"}>{m.quantity_bags > 0 ? "+" : ""}{formatNumber(m.quantity_bags)}</span> }, { header: "Reason", cell: (m) => m.reason ?? "—" },
            ]} />
            <Pager page={moves.data.page} pageSize={moves.data.page_size} total={moves.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {mode === "damage" ? <FormModal title="Write off damaged bags" onClose={() => setMode(null)} fields={[...common, { name: "quantity_bags", label: "Bags written off", type: "number", required: true, min: 1 }, { name: "reason", label: "What happened", type: "text", required: true }]} onSubmit={async (p) => { await post("inventory/finished-goods/adjustments", { ...p, movement_type: "damage" }); done(); }} /> : null}
      {mode === "adjust" ? <FormModal title="Adjust finished goods" intro="Use a negative number to remove bags." onClose={() => setMode(null)} fields={[...common, { name: "quantity_bags", label: "Change in bags, e.g. 10 or -10", type: "text", required: true }, { name: "reason", label: "Reason", type: "text", required: true }]} onSubmit={async (p) => { const q = Number(p.quantity_bags); if (!Number.isInteger(q) || q === 0) throw new Error("Enter a non-zero whole number"); await post("inventory/finished-goods/adjustments", { ...p, quantity_bags: q, movement_type: "adjustment" }); done(); }} /> : null}
      {mode === "count" ? <FormModal title="Record physical count" intro="The difference from the book balance is posted as an adjustment." onClose={() => setMode(null)} fields={[...common, { name: "counted_bags", label: "Bags counted", type: "number", required: true, min: 0 }, { name: "reason", label: "Note", type: "text", required: true, initial: "Periodic stock count" }]} onSubmit={async (p) => { await post("inventory/finished-goods/stock-counts", p); done(); }} /> : null}
    </>
  );
}
