"use client";

import { useState } from "react";

import { STATUS_TONE, type WalletRequest } from "@/components/wallet-parts";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { ApiError, post, type Page } from "@/lib/api";
import { formatDateTime, formatKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

export default function MoneyRequestsPage() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("pending");
  const [target, setTarget] = useState<{ req: WalletRequest; approve: boolean } | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const list = useGet<Page<WalletRequest>>("platform/wallet-requests", { page, page_size: 20, status });

  function close() { setTarget(null); setNote(""); setError(null); }

  async function confirm() {
    if (!target) return;
    setBusy(true);
    setError(null);
    try {
      await post(`platform/wallet-requests/${target.req.id}/${target.approve ? "approve" : "reject"}`, { note: note.trim() || undefined });
      close();
      list.reload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save your decision.");
    } finally {
      setBusy(false);
    }
  }

  const approving = target?.approve ?? false;
  const r = target?.req;
  return (
    <>
      <PageHeader title="Money requests" subtitle="Companies ask to add money to, or take money out of, their wallets. Approve only after the cash has really moved." />
      <Card actions={
        <Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="w-auto">
          <option value="pending">Waiting</option><option value="">All</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="cancelled">Cancelled</option>
        </Select>
      }>
        {list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty>No requests here.</Empty> : (
          <>
            <Table rows={list.data.items} rowKey={(x) => x.id} columns={[
              { header: "Company", cell: (x) => <span className="font-medium text-slate-900">{x.company_name}</span> },
              { header: "Request", cell: (x) => <Badge tone={x.kind === "deposit" ? "green" : "blue"}>{x.kind === "deposit" ? "Add money" : "Withdraw"}</Badge> },
              { header: "Amount", align: "right", cell: (x) => <span className="font-medium">{formatKobo(x.amount_kobo)}</span> },
              { header: "Reference", cell: (x) => <span className="block max-w-[14rem] truncate">{x.reference ?? "—"}</span> },
              { header: "Asked by", cell: (x) => <span>{x.requested_by}<span className="block text-xs text-slate-500">{formatDateTime(x.created_at)}</span></span> },
              { header: "Status", cell: (x) => <Badge tone={STATUS_TONE[x.status]}>{titleCase(x.status)}</Badge> },
              { header: "", cell: (x) => x.status === "pending" ? (
                <span className="flex gap-2">
                  <Button onClick={() => setTarget({ req: x, approve: true })}>Approve</Button>
                  <Button variant="secondary" onClick={() => setTarget({ req: x, approve: false })}>Reject</Button>
                </span>
              ) : (x.review_note ? <span className="block max-w-[14rem] truncate text-xs text-slate-500">{x.review_note}</span> : null) },
            ]} />
            <div className="px-4 pb-3"><Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} /></div>
          </>
        )}
      </Card>
      {target && r ? (
        <Modal title={approving ? "Approve this request?" : "Reject this request?"} onClose={busy ? () => undefined : close}>
          <p className="text-sm text-slate-600">
            {r.company_name} asked to {r.kind === "deposit" ? "add" : "withdraw"} <strong>{formatKobo(r.amount_kobo)}</strong>
            {r.reference ? <> (reference <span className="font-mono">{r.reference}</span>)</> : null}.{" "}
            {approving
              ? r.kind === "deposit"
                ? "Approving adds this to their wallet now. Check that the payment reached your bank first."
                : "Approving takes this out of their wallet now. Pay them the cash yourself."
              : "Their wallet stays as it is."}
          </p>
          <div className="mt-3">
            <Field label={approving ? "Note (optional)" : "Reason (they will see it)"} hint={approving ? undefined : "At least 5 characters."}>
              {(id, d) => <Input id={id} aria-describedby={d} maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />}
            </Field>
          </div>
          {error ? <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={close} disabled={busy} autoFocus>Cancel</Button>
            <Button onClick={confirm} disabled={busy || (!approving && note.trim().length < 5)} variant={approving ? "primary" : "danger"}>
              {busy ? "Saving…" : approving ? "Approve" : "Reject"}
            </Button>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
