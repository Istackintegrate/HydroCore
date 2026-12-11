"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, Pager, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { SUPPLIER_FIELDS, type Supplier } from "@/lib/types/supplier";

export default function SuppliersPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useGet<Page<Supplier>>("suppliers", { page, page_size: 25 });
  return (
    <>
      <PageHeader title="Suppliers" subtitle="Who you buy from and what you owe them." actions={can("suppliers:write") ? <Button onClick={() => setCreating(true)}>Add supplier</Button> : null} />
      <Card>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No suppliers yet.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(s) => s.id} onRowClick={(s) => router.push(`/suppliers/${s.id}`)} columns={[
              { header: "Name", cell: (s) => <span className="font-medium text-slate-900">{s.name}</span> },
              { header: "Contact", cell: (s) => s.contact_name ?? "—" },
              { header: "Phone", cell: (s) => s.phone ?? "—" },
              { header: "We owe", align: "right", cell: (s) => <span className={s.balance_kobo > 0 ? "font-medium text-amber-700" : ""}>{formatKobo(s.balance_kobo)}</span> },
              { header: "Status", cell: (s) => (s.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>) },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating ? <FormModal title="Add supplier" fields={SUPPLIER_FIELDS} onClose={() => setCreating(false)} onSubmit={async (p) => { const s = await post<Supplier>("suppliers", p); reload(); router.push(`/suppliers/${s.id}`); }} /> : null}
    </>
  );
}
