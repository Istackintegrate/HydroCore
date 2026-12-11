"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, Input, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { ROLE_NAMES } from "@/lib/types/roles";

interface User { id: number; email: string; full_name: string; role: string; department: string | null; is_active: boolean; mfa_enabled: boolean; locked_until: string | null; last_login_at: string | null }

export default function UsersPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useGet<Page<User>>("users", { page, page_size: 25, search, role });
  return (
    <>
      <PageHeader title="Staff" subtitle="Accounts and what each role may do." actions={can("users:manage") ? <Button onClick={() => setCreating(true)}>Add staff account</Button> : null} />
      <Card>
        <div className="mb-3 flex flex-wrap gap-3">
          <Input aria-label="Search staff" className="max-w-xs" placeholder="Search name or email…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <Select aria-label="Role" className="max-w-[12rem]" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }}><option value="">All roles</option>{ROLE_NAMES.map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</Select>
        </div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No staff found.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(u) => u.id} onRowClick={(u) => router.push(`/users/${u.id}`)} columns={[
              { header: "Name", cell: (u) => <span className="font-medium text-slate-900">{u.full_name}</span> }, { header: "Email", cell: (u) => u.email }, { header: "Role", cell: (u) => titleCase(u.role) },
              { header: "2FA", cell: (u) => (u.mfa_enabled ? <Badge tone="green">On</Badge> : <Badge tone="amber">Off</Badge>) },
              { header: "Last sign-in", cell: (u) => formatDateTime(u.last_login_at) },
              { header: "Status", cell: (u) => (!u.is_active ? <Badge>Inactive</Badge> : u.locked_until && u.locked_until > new Date().toISOString() ? <Badge tone="red">Locked</Badge> : <Badge tone="green">Active</Badge>) },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating ? <FormModal title="Add staff account" onClose={() => setCreating(false)} fields={[
        { name: "full_name", label: "Full name", type: "text", required: true }, { name: "email", label: "Email", type: "email", required: true },
        { name: "role", label: "Role", type: "select", required: true, options: ROLE_NAMES.map((r) => ({ value: r, label: titleCase(r) })) }, { name: "department", label: "Department", type: "text" },
        { name: "password", label: "Temporary password", type: "password", required: true, hint: "At least 12 characters with letters and digits. Share it securely; the person should change it." },
      ]} onSubmit={async (p) => { const u = await post<{ id: number }>("users", p); router.push(`/users/${u.id}`); }} /> : null}
    </>
  );
}
