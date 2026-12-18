"use client";

import { Badge, Field, Input, Table } from "@/components/ui";
import { formatDateTime, formatKobo } from "@/lib/format";

export interface WalletEntry {
  id: number; kind: string; amount_kobo: number; balance_after_kobo: number; description: string | null;
  counterparty_name: string | null; request_id: number | null; created_by: string; created_at: string;
}

export interface WalletRequest {
  id: number; company_id: number; company_name?: string | null; kind: "deposit" | "withdrawal"; amount_kobo: number;
  reference: string | null; note: string | null; status: "pending" | "approved" | "rejected" | "cancelled";
  review_note: string | null; requested_by: string; created_at: string; reviewed_at: string | null;
}

export const KIND_LABEL: Record<string, string> = {
  deposit: "Money added", withdrawal: "Money withdrawn", transfer_in: "Received", transfer_out: "Sent",
  adjustment_credit: "Added by HydroCore", adjustment_debit: "Deducted by HydroCore", payroll: "Staff pay",
};

export const STATUS_TONE = { pending: "amber", approved: "green", rejected: "red", cancelled: "slate" } as const;

export function EntryTable({ rows }: { rows: WalletEntry[] }) {
  return (
    <Table rows={rows} rowKey={(e) => e.id} columns={[
      { header: "When", cell: (e) => formatDateTime(e.created_at) },
      { header: "Type", cell: (e) => <Badge tone={e.amount_kobo > 0 ? "green" : "slate"}>{KIND_LABEL[e.kind] ?? e.kind}</Badge> },
      { header: "Details", cell: (e) => (
        <span>
          {e.counterparty_name ? <span className="font-medium text-slate-900">{e.kind === "transfer_in" ? "From" : "To"} {e.counterparty_name}</span> : null}
          {e.description ? <span className="block max-w-[18rem] truncate text-xs text-slate-500">{e.description}</span> : null}
          {!e.counterparty_name && !e.description ? "—" : null}
        </span>
      ) },
      { header: "Amount", align: "right", cell: (e) => <span className={e.amount_kobo > 0 ? "font-medium text-emerald-700" : "font-medium text-slate-800"}>{e.amount_kobo > 0 ? "+" : "−"}{formatKobo(Math.abs(e.amount_kobo))}</span> },
      { header: "Balance", align: "right", cell: (e) => formatKobo(e.balance_after_kobo) },
    ]} />
  );
}

/** A naira amount box: digits, commas and one decimal point, with a live "= ₦1,250.00" readout. */
export function MoneyField({ label, value, onChange, hint, error }: { label: string; value: string; onChange: (v: string) => void; hint?: string; error?: string }) {
  return (
    <Field label={label} hint={hint} error={error}>
      {(id, describedBy) => (
        <div className="relative">
          <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-slate-500">₦</span>
          <Input id={id} aria-describedby={describedBy} inputMode="decimal" autoComplete="off" placeholder="0.00" style={{ paddingLeft: "2rem" }} value={value}
            onChange={(e) => onChange(e.target.value.replace(/[^\d.,]/g, ""))} />
        </div>
      )}
    </Field>
  );
}
