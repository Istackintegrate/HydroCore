"use client";

import { useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Spinner, Table } from "@/components/ui";
import { ApiError, fieldErrors, post, type Page } from "@/lib/api";
import { formatDate, formatDateTime, formatKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { days, monthsFree, PAY_TONE, STATE_LABEL, STATE_TONE, type Plan, type SubPayment, type Subscription } from "@/lib/subscription";

type Period = "monthly" | "yearly";

export default function SubscriptionPage() {
  const sub = useGet<Subscription>("subscription");
  const history = useGet<Page<SubPayment>>("subscription/payments", { page: 1, page_size: 10 });
  const [period, setPeriod] = useState<Period>("monthly");
  const [choice, setChoice] = useState<Plan | null>(null);
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | undefined>();

  function close() { setChoice(null); setReference(""); setError(null); setFieldError(undefined); }

  async function submit() {
    if (!choice) return;
    setBusy(true); setError(null); setFieldError(undefined);
    try {
      await post("subscription/payments", { plan_code: choice.code, period, reference: reference.trim() });
      close(); sub.reload(); history.reload();
    } catch (e) {
      const f = fieldErrors(e);
      if (f.reference) setFieldError(f.reference);
      else setError(e instanceof ApiError ? e.message : "Could not send your payment details.");
    } finally { setBusy(false); }
  }

  async function cancel(p: SubPayment) {
    try { await post(`subscription/payments/${p.id}/cancel`); } finally { sub.reload(); history.reload(); }
  }

  const s = sub.data;
  const price = (p: Plan) => (period === "monthly" ? p.monthly_kobo : p.yearly_kobo);
  const bank = s?.bank;
  const bankReady = !!(bank?.bank_name && bank.account_number);
  const current = s?.plans.find((p) => p.code === s.plan_code);

  return (
    <>
      <PageHeader title="Subscription" subtitle="Your plan, how long it runs, and how to pay for it." />
      {sub.error ? <ErrorNote error={sub.error} onRetry={sub.reload} /> : !s ? <Spinner /> : (
        <>
          <section aria-label="Current plan" className="mb-5 overflow-hidden rounded-xl bg-gradient-to-br from-brand-900 via-brand-800 to-brand-600 p-5 text-white shadow-sm sm:p-6">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm text-brand-100">Your plan</p>
              <Badge tone={STATE_TONE[s.state]}>{STATE_LABEL[s.state]}</Badge>
            </div>
            <p className="mt-1 text-3xl font-semibold tracking-tight" data-testid="plan-title">
              {s.state === "trial" ? "Free trial" : current ? current.name : s.state === "free" ? "No charge" : "No active plan"}
            </p>
            {s.state === "free" ? <p className="mt-1 text-sm text-brand-100">This workspace is never charged.</p> : (
              <p className="mt-1 text-sm text-brand-100" data-testid="plan-days">
                {s.state === "restricted" ? `Limited to read-only by HydroCore${s.restricted_reason ? `: ${s.restricted_reason}` : ""}. Pay below, or contact support.`
                  : s.state === "expired" ? `Ended ${formatDate(s.ends_at)}. The account is read-only until you renew.`
                  : s.state === "grace" ? `Ended ${formatDate(s.ends_at)}. ${days(s.days_left)} left to pay before it becomes read-only.`
                  : `${days(s.days_left)} left. Runs until ${formatDate(s.ends_at)}.`}
              </p>
            )}
            {s.pending_payments ? <p className="mt-2 text-xs text-brand-100">{s.pending_payments} payment{s.pending_payments === 1 ? " is" : "s are"} waiting for HydroCore to confirm.</p> : null}
          </section>

          {s.state !== "free" ? (
            <>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-base font-semibold text-slate-900">Choose a plan</h2>
                <div role="group" aria-label="Billing period" className="inline-flex rounded-lg bg-slate-100 p-0.5 text-sm">
                  {(["monthly", "yearly"] as const).map((k) => (
                    <button key={k} type="button" aria-pressed={period === k} onClick={() => setPeriod(k)}
                      className={`rounded-md px-3 py-1.5 font-medium ${period === k ? "bg-white text-brand-700 shadow-sm" : "text-slate-600"}`}>
                      {k === "monthly" ? "Monthly" : "Yearly"}
                    </button>
                  ))}
                </div>
              </div>
              <div className="mb-5 grid gap-3 md:grid-cols-3">
                {s.plans.map((p) => {
                  const mine = p.code === s.plan_code && s.state === "active";
                  const free = monthsFree(p);
                  return (
                    <div key={p.code} className={`flex flex-col rounded-xl bg-white p-4 shadow-sm ring-1 ${mine ? "ring-2 ring-brand-500" : "ring-slate-200/80"}`}>
                      <div className="flex items-center justify-between">
                        <h3 className="text-base font-semibold text-slate-900">{p.name}</h3>
                        {mine ? <Badge tone="green">Your plan</Badge> : null}
                      </div>
                      <p className="mt-2 text-2xl font-semibold text-slate-900">{formatKobo(price(p))}<span className="text-sm font-normal text-slate-500"> / {period === "monthly" ? "month" : "year"}</span></p>
                      {period === "yearly" && free > 0 ? <p className="text-xs font-medium text-amber-600">{free} months free</p> : <p className="text-xs text-transparent" aria-hidden="true">.</p>}
                      <ul className="mt-3 space-y-1 text-sm text-slate-600">
                        <li>{p.max_users ? `Up to ${p.max_users} staff accounts` : "Unlimited staff accounts"}</li>
                        <li>{p.perks}</li>
                      </ul>
                      <Button className="mt-4" onClick={() => setChoice(p)} disabled={!bankReady || s.pending_payments >= 3}>
                        {mine ? "Renew this plan" : `Choose ${p.name}`}
                      </Button>
                    </div>
                  );
                })}
              </div>
              {!bankReady ? <p className="mb-5 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">HydroCore has not added its payment account yet. Please contact support to pay.</p> : null}
            </>
          ) : null}

          <Card title="Payment history">
            {history.error ? <ErrorNote error={history.error} onRetry={history.reload} /> : !history.data ? <Spinner /> : !history.data.items.length ? <Empty>No payments yet.</Empty> : (
              <Table rows={history.data.items} rowKey={(p) => p.id} columns={[
                { header: "Date", cell: (p) => formatDateTime(p.created_at) },
                { header: "Plan", cell: (p) => `${titleCase(p.plan_code)} · ${p.period === "monthly" ? "Monthly" : "Yearly"}` },
                { header: "Amount", align: "right", cell: (p) => <span className="font-medium">{formatKobo(p.amount_kobo)}</span> },
                { header: "Reference", cell: (p) => <span className="block max-w-[12rem] truncate">{p.reference}</span> },
                { header: "Status", cell: (p) => <span><Badge tone={PAY_TONE[p.status]}>{titleCase(p.status)}</Badge>{p.review_note ? <span className="block text-xs text-slate-500">{p.review_note}</span> : null}</span> },
                { header: "", cell: (p) => p.status === "pending" ? <Button variant="secondary" onClick={() => void cancel(p)}>Cancel</Button> : null },
              ]} />
            )}
          </Card>
        </>
      )}

      {choice && s ? (
        <Modal title={`Pay for ${choice.name}`} onClose={() => (busy ? undefined : close())}>
          <p className="text-sm text-slate-600">
            Send exactly <strong className="text-slate-900">{formatKobo(price(choice))}</strong> by bank transfer to the account below, then enter the transfer reference. HydroCore confirms it, usually within one working day, and your plan is extended.
          </p>
          <dl className="mt-4 space-y-2 rounded-lg bg-slate-50 p-3 text-sm">
            <div className="flex justify-between gap-3"><dt className="text-slate-500">Bank</dt><dd className="text-slate-900">{s.bank.bank_name}</dd></div>
            <div className="flex items-center justify-between gap-3"><dt className="text-slate-500">Account number</dt><dd className="flex items-center gap-2 font-mono text-slate-900">{s.bank.account_number}{s.bank.account_number ? <CopyButton plain text={s.bank.account_number} className="rounded-md px-2 py-0.5 text-xs font-medium text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50" /> : null}</dd></div>
            <div className="flex justify-between gap-3"><dt className="text-slate-500">Account name</dt><dd className="text-right text-slate-900">{s.bank.account_name}</dd></div>
          </dl>
          <div className="mt-4">
            <Field label="Transfer reference" error={fieldError} hint="The reference or session ID on your bank receipt.">
              {(id, d) => <Input id={id} aria-describedby={d} maxLength={120} autoComplete="off" value={reference} onChange={(e) => setReference(e.target.value)} />}
            </Field>
          </div>
          {error ? <p role="alert" className="mt-3 text-sm text-red-600">{error}</p> : null}
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={close} disabled={busy}>Cancel</Button>
            <Button onClick={() => void submit()} disabled={busy || reference.trim().length < 3}>{busy ? "Sending…" : "I have paid"}</Button>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
