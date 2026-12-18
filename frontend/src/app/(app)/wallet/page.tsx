"use client";

import { useRef, useState } from "react";

import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Pager, Select, Spinner } from "@/components/ui";
import { BankField } from "@/components/bank-field";
import { CopyButton } from "@/components/copy-button";
import { EntryTable, KIND_LABEL, MoneyField, STATUS_TONE, type WalletEntry, type WalletRequest } from "@/components/wallet-parts";
import { ApiError, fieldErrors, get, post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatKobo, newIdempotencyKey, nairaToKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Wallet { balance_kobo: number; code: string; pending_requests: number; pending_deposit_kobo: number; pending_withdrawal_kobo: number }
type Dialog = null | "deposit" | "withdrawal" | "send" | "receive";

function message(e: unknown, fallback: string): string {
  return e instanceof ApiError ? e.message : fallback;
}

function spaced(code: string): string {
  return code.replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3");
}

export default function WalletPage() {
  const { can } = useAuth();
  const canMove = can("wallet:manage");
  const [dialog, setDialog] = useState<Dialog>(null);
  const [page, setPage] = useState(1);
  const [kind, setKind] = useState("");
  const wallet = useGet<Wallet>("wallet");
  const entries = useGet<Page<WalletEntry>>("wallet/entries", { page, page_size: 15, kind });
  const requests = useGet<Page<WalletRequest>>("wallet/requests", { page: 1, page_size: 10, status: "pending" });

  function refresh() {
    wallet.reload();
    entries.reload();
    requests.reload();
  }
  function done() {
    setDialog(null);
    refresh();
  }

  async function cancel(r: WalletRequest) {
    try {
      await post(`wallet/requests/${r.id}/cancel`);
    } finally {
      refresh();
    }
  }

  return (
    <>
      <PageHeader title="Wallet" subtitle="Your company's money on HydroCore. Send it to another company, or ask to add or take out cash." />
      {wallet.error ? <ErrorNote error={wallet.error} onRetry={wallet.reload} /> : !wallet.data ? <Spinner /> : (
        <section aria-label="Balance" className="relative mb-5 overflow-hidden rounded-xl bg-gradient-to-br from-brand-900 via-brand-800 to-brand-600 p-5 text-white shadow-sm sm:p-6">
          <p className="text-sm text-brand-100">Available balance</p>
          <p className="mt-1 break-words text-3xl font-semibold tracking-tight sm:text-4xl" data-testid="balance">{formatKobo(wallet.data.balance_kobo)}</p>
          {wallet.data.pending_requests ? (
            <p className="mt-1 text-xs text-brand-100">
              {wallet.data.pending_requests} request{wallet.data.pending_requests === 1 ? "" : "s"} waiting for review
            </p>
          ) : null}
          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg bg-white/10 px-3 py-2 text-sm">
            <span className="text-brand-100">Wallet code</span>
            <span className="font-mono text-base tracking-wider" data-testid="code">{spaced(wallet.data.code)}</span>
            <CopyButton plain text={wallet.data.code} className="ml-auto rounded-md px-2 py-1 text-xs font-medium text-white ring-1 ring-white/30 hover:bg-white/10" />
          </div>
          {canMove ? (
            <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
              <button type="button" onClick={() => setDialog("deposit")} className="rounded-lg bg-white px-3 py-2.5 text-sm font-medium text-brand-800 shadow-sm hover:bg-brand-50">Add money</button>
              <button type="button" onClick={() => setDialog("send")} className="rounded-lg bg-white px-3 py-2.5 text-sm font-medium text-brand-800 shadow-sm hover:bg-brand-50">Send money</button>
              <button type="button" onClick={() => setDialog("receive")} className="rounded-lg bg-white/10 px-3 py-2.5 text-sm font-medium text-white ring-1 ring-white/30 hover:bg-white/15">Receive money</button>
              <button type="button" onClick={() => setDialog("withdrawal")} className="rounded-lg bg-white/10 px-3 py-2.5 text-sm font-medium text-white ring-1 ring-white/30 hover:bg-white/15">Withdraw</button>
            </div>
          ) : null}
        </section>
      )}

      {requests.data?.items.length ? (
        <Card title="Waiting for review" className="mb-5">
          <ul className="divide-y divide-slate-100">
            {requests.data.items.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
                <div className="min-w-0">
                  <p className="font-medium text-slate-900">{r.kind === "deposit" ? "Add" : "Withdraw"} {formatKobo(r.amount_kobo)}</p>
                  <p className="truncate text-xs text-slate-500">{formatDateTime(r.created_at)}{r.reference ? ` · Ref ${r.reference}` : ""}</p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone="amber">Pending</Badge>
                  {canMove ? <Button variant="secondary" onClick={() => cancel(r)}>Cancel</Button> : null}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card title="Transactions" actions={
        <Select aria-label="Filter by type" value={kind} onChange={(e) => { setKind(e.target.value); setPage(1); }} className="w-auto">
          <option value="">All types</option>
          {Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </Select>
      }>
        {entries.error ? <ErrorNote error={entries.error} onRetry={entries.reload} /> : entries.loading && !entries.data ? <Spinner /> : !entries.data?.items.length ? <Empty>No transactions yet.</Empty> : (
          <>
            <EntryTable rows={entries.data.items} />
            <div className="px-4 pb-3"><Pager page={entries.data.page} pageSize={entries.data.page_size} total={entries.data.total} onPage={setPage} /></div>
          </>
        )}
      </Card>

      {dialog === "receive" && wallet.data ? <ReceiveDialog code={wallet.data.code} onClose={() => setDialog(null)} /> : null}
      {dialog === "send" && wallet.data ? <SendDialog balance={wallet.data.balance_kobo} onClose={() => setDialog(null)} onDone={done} /> : null}
      {(dialog === "deposit" || dialog === "withdrawal") && wallet.data ? (
        <RequestDialog kind={dialog} balance={wallet.data.balance_kobo} onClose={() => setDialog(null)} onDone={done} />
      ) : null}
    </>
  );
}

function ReceiveDialog({ code, onClose }: { code: string; onClose: () => void }) {
  return (
    <Modal title="Receive money" onClose={onClose}>
      <p className="text-sm text-slate-600">Give this code to the company that wants to pay you. They choose Send money, type the code, and the money arrives here at once.</p>
      <p className="mt-4 rounded-lg bg-slate-50 py-4 text-center font-mono text-2xl tracking-widest text-slate-900">{spaced(code)}</p>
      <div className="mt-5 flex justify-end gap-2">
        <CopyButton text={code} label="Copy code" />
        <Button onClick={onClose} autoFocus>Done</Button>
      </div>
    </Modal>
  );
}

function SendDialog({ balance, onClose, onDone }: { balance: number; onClose: () => void; onDone: () => void }) {
  const [code, setCode] = useState("");
  const [to, setTo] = useState<string | null>(null);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());
  const kobo = nairaToKobo(amount);
  const digits = code.replace(/\D/g, "");

  async function check() {
    setBusy(true);
    setError(null);
    setTo(null);
    try {
      const r = await get<{ company_name: string; is_self: boolean }>("wallet/lookup", { code: digits });
      if (r.is_self) setError("That is your own wallet code.");
      else setTo(r.company_name);
    } catch (e) {
      setError(message(e, "Could not check that code."));
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    if (!kobo || !to) return;
    setBusy(true);
    setError(null);
    try {
      await post("wallet/transfer", { code: digits, amount_kobo: kobo, note: note.trim() || null, idempotency_key: key.current });
      onDone();
    } catch (e) {
      const fe = fieldErrors(e);
      setError(fe.amount_kobo ?? message(e, "The transfer did not go through."));
      setBusy(false);
    }
  }

  const tooMuch = kobo !== null && kobo > balance;
  return (
    <Modal title="Send money" onClose={busy ? () => undefined : onClose}>
      <div className="space-y-3">
        <Field label="Wallet code of the receiving company">
          {(id) => (
            <div className="flex gap-2">
              <Input id={id} inputMode="numeric" autoComplete="off" placeholder="10-digit code" value={code} maxLength={13}
                onChange={(e) => { setCode(e.target.value.replace(/[^\d ]/g, "")); setTo(null); setError(null); }} />
              <Button variant="secondary" type="button" onClick={check} disabled={busy || digits.length !== 10}>Check</Button>
            </div>
          )}
        </Field>
        {to ? (
          <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">You are sending to <strong className="font-semibold">{to}</strong>.</p>
        ) : null}
        {to ? (
          <>
            <MoneyField label="Amount" value={amount} onChange={setAmount} hint={`You can send up to ${formatKobo(balance)}.`}
              error={tooMuch ? "That is more than your balance." : amount && !kobo ? "Enter a valid amount, like 5,000 or 1250.50." : undefined} />
            <Field label="Note (optional)">{(id) => <Input id={id} maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
          </>
        ) : null}
        {error ? <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button onClick={send} disabled={busy || !to || !kobo || tooMuch}>{busy ? "Sending…" : kobo && to ? `Send ${formatKobo(kobo)}` : "Send"}</Button>
      </div>
    </Modal>
  );
}

function RequestDialog({ kind, balance, onClose, onDone }: { kind: "deposit" | "withdrawal"; balance: number; onClose: () => void; onDone: () => void }) {
  const [amount, setAmount] = useState("");
  const [reference, setReference] = useState("");
  const [bank, setBank] = useState("");
  const [acct, setAcct] = useState("");
  const [acctName, setAcctName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const kobo = nairaToKobo(amount);
  const deposit = kind === "deposit";
  const payoutOk = deposit ? true : bank.trim().length >= 2 && /^\d{10}$/.test(acct) && acctName.trim().length > 0;
  const tooMuch = !deposit && kobo !== null && kobo > balance;

  async function submit() {
    if (!kobo) return;
    setBusy(true);
    setError(null);
    try {
      const where = deposit ? reference.trim() : `${bank.trim()} ${acct} ${acctName.trim()}`.slice(0, 120);
      await post("wallet/requests", { kind, amount_kobo: kobo, reference: where || null });
      onDone();
    } catch (e) {
      setError(message(e, "Could not send the request."));
      setBusy(false);
    }
  }

  return (
    <Modal title={deposit ? "Add money" : "Withdraw money"} onClose={busy ? () => undefined : onClose}>
      <p className="mb-3 text-sm text-slate-600">
        {deposit
          ? "Pay the amount to HydroCore by bank transfer, then tell us here with the transfer reference. Your wallet is topped up as soon as HydroCore confirms the payment."
          : "Say how much you want paid out. Your wallet is reduced, and the cash is sent to you, once HydroCore approves the request."}
      </p>
      <div className="space-y-3">
        <MoneyField label="Amount" value={amount} onChange={setAmount}
          hint={deposit ? undefined : `Available: ${formatKobo(balance)}`}
          error={tooMuch ? "That is more than your balance." : amount && !kobo ? "Enter a valid amount, like 5,000 or 1250.50." : undefined} />
        {deposit ? (
          <Field label="Bank transfer reference">
            {(id) => <Input id={id} maxLength={120} value={reference} onChange={(e) => setReference(e.target.value)} />}
          </Field>
        ) : (
          <>
            <BankField label="Pay it to this bank" value={bank} onChange={setBank} />
            <Field label="Account number" error={acct && !/^\d{10}$/.test(acct) ? "Account numbers have 10 digits." : undefined}>
              {(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" maxLength={10} value={acct} onChange={(e) => setAcct(e.target.value.replace(/\D/g, ""))} />}
            </Field>
            <Field label="Account name">{(id) => <Input id={id} maxLength={60} value={acctName} onChange={(e) => setAcctName(e.target.value)} />}</Field>
          </>
        )}
        {error ? <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button onClick={submit} disabled={busy || !kobo || tooMuch || !payoutOk}>{busy ? "Sending…" : "Send request"}</Button>
      </div>
    </Modal>
  );
}
