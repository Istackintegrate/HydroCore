"use client";

import { useState } from "react";

import { Button, Empty, ErrorNote, Field, Input, Modal, Pager, Spinner } from "@/components/ui";
import { EntryTable, MoneyField, type WalletEntry } from "@/components/wallet-parts";
import { ApiError, post, type Page } from "@/lib/api";
import { formatKobo, nairaToKobo, newIdempotencyKey } from "@/lib/format";
import { useGet } from "@/lib/hooks";

/** The platform owner adds money to, or deducts money from, one company's wallet. A reason is always kept. */
export function OwnerWalletModal({ company, onClose, onChanged }: { company: { id: number; name: string; balance_kobo: number }; onClose: () => void; onChanged: () => void }) {
  const [mode, setMode] = useState<"credit" | "debit">("credit");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [balance, setBalance] = useState(company.balance_kobo);
  const [page, setPage] = useState(1);
  const [key, setKey] = useState(newIdempotencyKey);
  const [flash, setFlash] = useState<string | null>(null);
  const ledger = useGet<Page<WalletEntry>>(`platform/companies/${company.id}/wallet/entries`, { page, page_size: 8 });
  const kobo = nairaToKobo(amount);
  const tooMuch = mode === "debit" && kobo !== null && kobo > balance;
  const reasonOk = reason.trim().length >= 5;

  async function submit() {
    if (!kobo || !reasonOk) return;
    setBusy(true);
    setError(null);
    setFlash(null);
    try {
      const entry = await post<WalletEntry>(`platform/companies/${company.id}/wallet/${mode}`, { amount_kobo: kobo, reason: reason.trim(), idempotency_key: key });
      setBalance(entry.balance_after_kobo);
      setFlash(`${mode === "credit" ? "Added" : "Deducted"} ${formatKobo(kobo)}. New balance ${formatKobo(entry.balance_after_kobo)}.`);
      setAmount("");
      setReason("");
      setKey(newIdempotencyKey());
      setPage(1);
      ledger.reload();
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not update the wallet.");
    } finally {
      setBusy(false);
    }
  }

  const tab = (m: "credit" | "debit", label: string) => (
    <button type="button" role="tab" aria-selected={mode === m} onClick={() => { setMode(m); setError(null); setFlash(null); }}
      className={`flex-1 rounded-md px-3 py-2 text-sm font-medium transition ${mode === m ? "bg-white text-brand-800 shadow-sm" : "text-slate-600 hover:text-slate-900"}`}>
      {label}
    </button>
  );

  return (
    <Modal title={`${company.name} wallet`} onClose={busy ? () => undefined : onClose}>
      <div className="rounded-lg bg-brand-950 px-4 py-3 text-white">
        <p className="text-xs text-brand-100">Balance</p>
        <p className="text-2xl font-semibold" data-testid="owner-balance">{formatKobo(balance)}</p>
      </div>
      <div role="tablist" aria-label="Wallet action" className="mt-4 flex gap-1 rounded-lg bg-slate-100 p-1">
        {tab("credit", "Add money")}
        {tab("debit", "Deduct money")}
      </div>
      <div className="mt-3 space-y-3">
        <MoneyField label="Amount" value={amount} onChange={setAmount}
          error={tooMuch ? "That is more than the wallet holds." : amount && !kobo ? "Enter a valid amount, like 5,000 or 1250.50." : undefined} />
        <Field label="Reason (kept on record)" hint="At least 5 characters.">{(id, d) => <Input id={id} aria-describedby={d} maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
        {flash ? <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{flash}</p> : null}
        {error ? <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
        <Button onClick={submit} disabled={busy || !kobo || !reasonOk || tooMuch} variant={mode === "debit" ? "danger" : "primary"} className="w-full">
          {busy ? "Saving…" : kobo ? `${mode === "credit" ? "Add" : "Deduct"} ${formatKobo(kobo)}` : mode === "credit" ? "Add money" : "Deduct money"}
        </Button>
      </div>
      <h3 className="mb-1 mt-5 text-sm font-semibold text-slate-800">Recent activity</h3>
      {ledger.error ? <ErrorNote error={ledger.error} onRetry={ledger.reload} /> : ledger.loading && !ledger.data ? <Spinner /> : !ledger.data?.items.length ? <Empty>Nothing yet.</Empty> : (
        <>
          <EntryTable rows={ledger.data.items} />
          <Pager page={ledger.data.page} pageSize={ledger.data.page_size} total={ledger.data.total} onPage={setPage} />
        </>
      )}
    </Modal>
  );
}
