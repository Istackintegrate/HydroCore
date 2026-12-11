"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { OrderForm } from "@/components/order-form";
import { StatusBadge } from "@/components/status";
import { Button, Card, Empty, ErrorNote, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import type { Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Order { id: number; order_number: string; customer_name: string | null; channel: string; status: string; total_kobo: number; created_at: string }

export default function SalesOrdersPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useGet<Page<Order>>("sales-orders", { page, page_size: 25, status });
  return (
    <>
      <PageHeader title="Sales orders" subtitle="Draft, confirm and track orders." actions={can("sales:write") ? <Button onClick={() => setCreating(true)}>New order</Button> : null} />
      <Card>
        <div className="mb-3 max-w-xs">
          <Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">All statuses</option>
            {["draft", "confirmed", "cancelled"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
          </Select>
        </div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No orders yet.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(o) => o.id} onRowClick={(o) => router.push(`/sales-orders/${o.id}`)} columns={[
              { header: "Order", cell: (o) => <span className="font-medium">{o.order_number}</span> },
              { header: "Customer", cell: (o) => o.customer_name ?? "Walk-in" },
              { header: "Channel", cell: (o) => titleCase(o.channel) },
              { header: "Status", cell: (o) => <StatusBadge status={o.status} /> },
              { header: "Total", align: "right", cell: (o) => formatKobo(o.total_kobo) },
              { header: "Created", cell: (o) => formatDateTime(o.created_at) },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating ? <OrderForm onClose={() => setCreating(false)} onCreated={(id) => router.push(`/sales-orders/${id}`)} /> : null}
    </>
  );
}
