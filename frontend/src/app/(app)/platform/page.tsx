"use client";

import { useState } from "react";

import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Pager, Select, Spinner, Stat, Table } from "@/components/ui";
import { ApiError, post, type Page } from "@/lib/api";
import { CopyButton } from "@/components/copy-button";
import { OwnerWalletModal } from "@/components/owner-wallet-modal";
import { formatDateTime, formatKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Company {
  id: number; name: string; slug: string; status: "active" | "suspended"; is_home: boolean; created_at: string;
  suspended_at: string | null; suspended_reason: string | null; user_count: number; active_user_count: number;
  last_login_at: string | null; admin_email: string | null; admin_name: string | null; balance_kobo: number;
}
interface Demo { company_name: string; email: string; password: string }
interface Summary { pending_applications: number; companies: number; active: number; suspended: number; joined_last_30_days: number; users: number; wallet_total_kobo: number; pending_wallet_requests: number }

export default function PlatformPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [target, setTarget] = useState<Company | null>(null);
  const [walletOf, setWalletOf] = useState<Company | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [demo, setDemo] = useState<Demo | null>(null);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);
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

  async function openDemo() {
    setDemoBusy(true);
    setDemoError(null);
    try {
      setDemo(await post<Demo>("platform/demo"));
      list.reload();
      summary.reload();
    } catch (e) {
      setDemoError(e instanceof ApiError ? e.message : "Could not create the demo company.");
    } finally {
      setDemoBusy(false);
    }
  }

  const suspending = target?.status === "active";
  return (
    <>
      <PageHeader
        title="Companies"
        subtitle="Every company registered on HydroCore. Only you can see this page."
        actions={<Button variant="secondary" onClick={openDemo} disabled={demoBusy}>{demoBusy ? "Preparing demo…" : "See what customers get"}</Button>}
      />
      {demoError ? <p role="alert" className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{demoError}</p> : null}
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        <Stat label="Waiting for review" value={summary.data?.pending_applications ?? "—"} tone={summary.data?.pending_applications ? "amber" : undefined} />
        <Stat label="Companies" value={summary.data?.companies ?? "—"} />
        <Stat label="Active" value={summary.data?.active ?? "—"} />
        <Stat label="Suspended" value={summary.data?.suspended ?? "—"} tone={summary.data?.suspended ? "amber" : undefined} />
        <Stat label="Joined in 30 days" value={summary.data?.joined_last_30_days ?? "—"} sub={summary.data ? `${summary.data.users} users in total` : undefined} />
        <Stat label="Money held" value={summary.data ? formatKobo(summary.data.wallet_total_kobo) : "—"} sub={summary.data?.pending_wallet_requests ? `${summary.data.pending_wallet_requests} money requests waiting` : "In all company wallets"} />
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
              { header: "Wallet", align: "right", cell: (c) => <span className="font-medium text-slate-900">{formatKobo(c.balance_kobo)}</span> },
              { header: "Status", cell: (c) => <Badge tone={c.status === "active" ? "green" : "amber"}>{c.status === "active" ? "Active" : "Suspended"}</Badge> },
              { header: "", cell: (c) => (
                <span className="flex gap-2">
                  <Button variant="secondary" onClick={() => setWalletOf(c)}>Wallet</Button>
                  {c.is_home ? null : <Button variant="secondary" onClick={() => setTarget(c)}>{c.status === "active" ? "Suspend" : "Reactivate"}</Button>}
                </span>
              ) },
            ]} />
            <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {walletOf ? <OwnerWalletModal company={walletOf} onClose={() => setWalletOf(null)} onChanged={() => { list.reload(); summary.reload(); }} /> : null}
      {demo ? (
        <Modal title="Demo company ready" onClose={() => setDemo(null)}>
          <p className="text-sm text-slate-600">
            {demo.company_name} is a real workspace filled with sample stock, suppliers, customers, orders and expenses. This is exactly what each customer company gets.
          </p>
          <dl className="mt-4 space-y-2 rounded-lg bg-slate-50 p-3 text-sm">
            <div className="flex justify-between gap-3"><dt className="text-slate-500">Email</dt><dd className="font-mono text-slate-900">{demo.email}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-slate-500">Password</dt><dd className="font-mono text-slate-900">{demo.password}</dd></div>
          </dl>
          <p className="mt-3 text-xs text-slate-500">
            This password is shown once. Open the sign-in page in a private window, so you stay signed in here as the owner. Pressing the button again makes a new password.
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <CopyButton text={`${demo.email}\n${demo.password}`} label="Copy login" />
            <Button onClick={() => setDemo(null)}>Done</Button>
          </div>
        </Modal>
      ) : null}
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
