"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, Input, PageHeader, Pager, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { CUSTOMER_FIELDS, type Customer } from "@/lib/types/customer";

export default function CustomersPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useGet<Page<Customer>>("customers", { page, page_size: 25, search });

  return (
    <>
      <PageHeader title="Customers" subtitle="Accounts, credit limits and what each customer owes." actions={can("customers:write") ? <Button onClick={() => setCreating(true)}>Add customer</Button> : null} />
      <Card>
        <div className="mb-3 max-w-xs">
          <Input aria-label="Search customers" placeholder="Search by name…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        </div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No customers found.</Empty> : (
          <>
            <Table
              rows={data.items}
              rowKey={(c) => c.id}
              onRowClick={(c) => router.push(`/customers/${c.id}`)}
              columns={[
                { header: "Name", cell: (c) => <span className="font-medium text-slate-900">{c.business_name ?? c.name}</span> },
                { header: "Type", cell: (c) => titleCase(c.customer_type) },
                { header: "Phone", cell: (c) => c.phone ?? "—" },
                { header: "Credit limit", align: "right", cell: (c) => formatKobo(c.credit_limit_kobo) },
                { header: "Owes", align: "right", cell: (c) => <span className={c.outstanding_kobo > 0 ? "font-medium text-amber-700" : ""}>{formatKobo(c.outstanding_kobo)}</span> },
                { header: "Status", cell: (c) => (c.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>) },
              ]}
            />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating ? <FormModal title="Add customer" fields={CUSTOMER_FIELDS} onClose={() => setCreating(false)} onSubmit={async (p) => { const c = await post<Customer>("customers", p); reload(); router.push(`/customers/${c.id}`); }} /> : null}
    </>
  );
}
