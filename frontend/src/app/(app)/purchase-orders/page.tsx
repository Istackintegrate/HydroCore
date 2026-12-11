"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { StatusBadge } from "@/components/status";
import { PoForm } from "@/components/po-form";
import { Button, Card, Empty, ErrorNote, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Po { id: number; po_number: string; supplier_name: string; status: string; total_kobo: number; created_at: string }

export default function PurchaseOrdersPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useGet<Page<Po>>("purchase-orders", { page, page_size: 25, status });
  return (
    <>
      <PageHeader title="Purchase orders" subtitle="Approval must come from someone other than the creator." actions={can("procurement:write") ? <Button onClick={() => setCreating(true)}>New purchase order</Button> : null} />
      <Card>
        <div className="mb-3 max-w-xs"><Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{["draft", "approved", "partially_received", "received", "cancelled"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select></div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No purchase orders.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(p) => p.id} onRowClick={(p) => router.push(`/purchase-orders/${p.id}`)} columns={[
              { header: "PO", cell: (p) => <span className="font-medium">{p.po_number}</span> },
              { header: "Supplier", cell: (p) => p.supplier_name },
              { header: "Status", cell: (p) => <StatusBadge status={p.status} /> },
              { header: "Total", align: "right", cell: (p) => formatKobo(p.total_kobo) },
              { header: "Created", cell: (p) => formatDateTime(p.created_at) },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating ? <PoForm onClose={() => setCreating(false)} onCreated={(id) => router.push(`/purchase-orders/${id}`)} /> : null}
    </>
  );
}
