"use client";

import { useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, Spinner, Table } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Product { id: number; sku: string; name: string; sachet_volume_ml: number; sachets_per_bag: number; price_per_bag_kobo: number; is_active: boolean }

export default function ProductsPage() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useGet<{ items: Product[] }>("products");
  const [editing, setEditing] = useState<Product | "new" | null>(null);
  const p = editing && editing !== "new" ? editing : null;
  return (
    <>
      <PageHeader title="Products" subtitle="Sachet sizes, bag counts and list prices." actions={can("products:write") ? <Button onClick={() => setEditing("new")}>Add product</Button> : null} />
      <Card>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No products yet.</Empty> : (
          <Table rows={data.items} rowKey={(x) => x.id} onRowClick={can("products:write") ? setEditing : undefined} columns={[
            { header: "SKU", cell: (x) => x.sku },
            { header: "Name", cell: (x) => <span className="font-medium text-slate-900">{x.name}</span> },
            { header: "Sachet", align: "right", cell: (x) => `${x.sachet_volume_ml} ml` },
            { header: "Sachets per bag", align: "right", cell: (x) => x.sachets_per_bag },
            { header: "Price per bag", align: "right", cell: (x) => formatKobo(x.price_per_bag_kobo) },
            { header: "Status", cell: (x) => (x.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>) },
          ]} />
        )}
      </Card>
      {editing === "new" ? <FormModal title="Add product" onClose={() => setEditing(null)} fields={[
        { name: "sku", label: "SKU", type: "text", required: true },
        { name: "name", label: "Name", type: "text", required: true },
        { name: "sachet_volume_ml", label: "Sachet volume (ml)", type: "number", required: true, min: 1, max: 5000 },
        { name: "sachets_per_bag", label: "Sachets per bag", type: "number", required: true, min: 1, max: 1000 },
        { name: "price_per_bag_kobo", label: "List price per bag", type: "kobo", required: true },
      ]} onSubmit={async (b) => { await post("products", b); reload(); }} /> : null}
      {p ? <FormModal title={`Edit ${p.name}`} intro="Existing batches keep the sachets-per-bag they were planned with." onClose={() => setEditing(null)} fields={[
        { name: "name", label: "Name", type: "text", required: true, initial: p.name },
        { name: "sachets_per_bag", label: "Sachets per bag", type: "number", required: true, min: 1, max: 1000, initial: String(p.sachets_per_bag) },
        { name: "price_per_bag_kobo", label: "List price per bag", type: "kobo", required: true, initial: String(p.price_per_bag_kobo / 100) },
        { name: "is_active", label: "Status", type: "select", required: true, initial: String(p.is_active), options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
      ]} onSubmit={async (b) => { await patch(`products/${p.id}`, { ...b, is_active: b.is_active === "true" }); reload(); }} /> : null}
    </>
  );
}
