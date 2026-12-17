"use client";

import { useState } from "react";

import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Pager, Select, Spinner, Stat, Table } from "@/components/ui";
import { ApiError, post, type Page } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Company {
  id: number; name: string; slug: string; status: "active" | "suspended"; is_home: boolean; created_at: string;
  suspended_at: string | null; suspended_reason: string | null; user_count: number; active_user_count: number;
  last_login_at: string | null; admin_email: string | null; admin_name: string | null;
}
interface Summary { pending_applications: number; companies: number; active: number; suspended: number; joined_last_30_days: number; users: number }

export default function PlatformPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [target, setTarget] = useState<Company | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const summary = useGet<Summary>("platform/summary");
  const list = useGet<Page<Company>>("platform/companies", { page, page_size: 20, search, status });

  function close() { setTarget(null); setReason(""); setActionError(null); }

  async function confirm() {
    if (!target) return;
    setBusy(true);
    setActionError(null);
    try {
      if (target.status === "active") await post(`platform/companies/${target.id}/suspend`, reason.trim() ? { reason: reason.trim() } : {});
      else await post(`platform/companies/${target.id}/reactivate`);
      close();
      list.reload();
      summary.reload();
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Could not update the company.");
    } finally {
      setBusy(false);
    }
  }

  const suspending = target?.status === "active";
  return (
    <>
      <PageHeader title="Companies" subtitle="Every company registered on Stokvia. Only you can see this page." />
      <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Stat label="Waiting for review" value={summary.data?.pending_applications ?? "—"} tone={summary.data?.pending_applications ? "amber" : undefined} />
        <Stat label="Companies" value={summary.data?.companies ?? "—"} />
        <Stat label="Active" value={summary.data?.active ?? "—"} />
        <Stat label="Suspended" value={summary.data?.suspended ?? "—"} tone={summary.data?.suspended ? "amber" : undefined} />
        <Stat label="Joined in 30 days" value={summary.data?.joined_last_30_days ?? "—"} sub={summary.data ? `${summary.data.users} users in total` : undefined} />
      </div>
      <Card>
        <div className="mb-3 grid gap-3 sm:grid-cols-[1fr_12rem]">
          <Field label="Search by company name">{(id) => <Input id={id} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />}</Field>
          <Field label="Status">{(id) => (
            <Select id={id} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              <option value="">All</option><option value="active">Active</option><option value="suspended">Suspended</option>
            </Select>
          )}</Field>
        </div>
        {list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty>No companies match.</Empty> : (
          <>
            <Table rows={list.data.items} rowKey={(c) => c.id} columns={[
              { header: "Company", cell: (c) => <span className="font-medium text-slate-900">{c.name}{c.is_home ? <span className="ml-2 text-xs font-normal text-slate-500">your workspace</span> : null}</span> },
              { header: "Administrator", cell: (c) => c.admin_email ? <span>{c.admin_name}<span className="block text-xs text-slate-500">{c.admin_email}</span></span> : "—" },
              { header: "Users", cell: (c) => `${c.active_user_count} of ${c.user_count}` },
              { header: "Joined", cell: (c) => formatDateTime(c.created_at) },
              { header: "Last sign-in", cell: (c) => (c.last_login_at ? formatDateTime(c.last_login_at) : "Never") },
              { header: "Status", cell: (c) => <Badge tone={c.status === "active" ? "green" : "amber"}>{c.status === "active" ? "Active" : "Suspended"}</Badge> },
              { header: "", cell: (c) => c.is_home ? null : (
                <Button variant="secondary" onClick={() => setTarget(c)}>{c.status === "active" ? "Suspend" : "Reactivate"}</Button>
              ) },
            ]} />
            <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {target ? (
        <Modal title={suspending ? `Suspend ${target.name}?` : `Reactivate ${target.name}?`} onClose={close}>
          <p className="mb-3 text-sm text-slate-600">
            {suspending
              ? "Everyone at this company is signed out and cannot sign in until you reactivate it. Their data is kept."
              : "People at this company can sign in again straight away."}
          </p>
          {suspending ? <Field label="Reason (optional)">{(id) => <Input id={id} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field> : null}
          {actionError ? <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{actionError}</p> : null}
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={close} autoFocus>Cancel</Button>
            <Button onClick={confirm} disabled={busy}>{busy ? "Saving…" : suspending ? "Suspend company" : "Reactivate company"}</Button>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
