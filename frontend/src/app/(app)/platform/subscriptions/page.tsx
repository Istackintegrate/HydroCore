"use client";

import { useState } from "react";

import { BankField } from "@/components/bank-field";
import { MoneyField } from "@/components/wallet-parts";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Pager, Select, Spinner, Stat, Table } from "@/components/ui";
import { ApiError, fieldErrors, patch, post, type Page } from "@/lib/api";
import { formatDateTime, formatKobo, nairaToKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { days, PAY_TONE, STATE_LABEL, STATE_TONE, type Plan, type SubPayment } from "@/lib/subscription";

interface Counts { subscribed_companies: number; trial_companies: number; payment_due_companies: number; restricted_companies: number }
interface Co { id: number; name: string; is_home: boolean; admin_email: string | null; plan_code: string | null; subscription_state: string; subscription_days_left: number | null; subscription_ends_at: string | null }

interface Settings { bank_name: string | null; account_number: string | null; account_name: string | null; grace_days: number; trial_days: number }

const naira = (kobo: number) => String(kobo / 100);

export default function SubscriptionsAdminPage() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("pending");
  const [target, setTarget] = useState<{ pay: SubPayment; approve: boolean } | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Plan | null>(null);
  const [editSettings, setEditSettings] = useState(false);
  const list = useGet<Page<SubPayment>>("subscription/admin/payments", { page, page_size: 20, status });
  const plans = useGet<{ items: Plan[] }>("subscription/admin/plans");
  const settings = useGet<Settings>("subscription/admin/settings");
  const counts = useGet<Counts>("platform/summary");
  const [view, setView] = useState("");
  const companies = useGet<Page<Co>>("platform/companies", { page: 1, page_size: 100 });
  const rows = (companies.data?.items ?? []).filter((c) => !c.is_home && (!view || c.subscription_state === view));

  function close() { setTarget(null); setNote(""); setError(null); }
  async function confirm() {
    if (!target) return;
    setBusy(true); setError(null);
    try {
      await post(`subscription/admin/payments/${target.pay.id}/${target.approve ? "approve" : "reject"}`, { note: note.trim() || undefined });
      close(); list.reload();
    } catch (e) { setError(e instanceof ApiError ? e.message : "Could not save your decision."); }
    finally { setBusy(false); }
  }

  const s = settings.data;
  return (
    <>
      <PageHeader title="Subscriptions" subtitle="Confirm the payments companies send, and set the plans, prices and the account they pay into." />
      {s && !(s.bank_name && s.account_number) ? (
        <p className="mb-4 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">Add the bank account companies should pay into. Until then they cannot choose a plan.</p>
      ) : null}

      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Subscribed" value={counts.data?.subscribed_companies ?? "—"} sub="Paid and active" />
        <Stat label="On free trial" value={counts.data?.trial_companies ?? "—"} />
        <Stat label="Payment due" value={counts.data?.payment_due_companies ?? "—"} tone={counts.data?.payment_due_companies ? "amber" : undefined} sub="Trial or plan ended" />
        <Stat label="Restricted" value={counts.data?.restricted_companies ?? "—"} tone={counts.data?.restricted_companies ? "red" : undefined} sub="Read-only" />
      </div>

      <Card title="Payments to confirm" actions={
        <Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="w-auto">
          <option value="pending">Waiting</option><option value="">All</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="cancelled">Cancelled</option>
        </Select>
      }>
        {list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty>No payments here.</Empty> : (
          <>
            <Table rows={list.data.items} rowKey={(x) => x.id} columns={[
              { header: "Company", cell: (x) => <span className="font-medium text-slate-900">{x.company_name}</span> },
              { header: "Plan", cell: (x) => `${titleCase(x.plan_code)} · ${x.period === "monthly" ? "Monthly" : "Yearly"}` },
              { header: "Amount", align: "right", cell: (x) => <span className="font-medium">{formatKobo(x.amount_kobo)}</span> },
              { header: "Bank reference", cell: (x) => <span className="block max-w-[14rem] truncate font-mono text-xs">{x.reference}</span> },
              { header: "Sent by", cell: (x) => <span>{x.requested_by}<span className="block text-xs text-slate-500">{formatDateTime(x.created_at)}</span></span> },
              { header: "Status", cell: (x) => <Badge tone={PAY_TONE[x.status]}>{titleCase(x.status)}</Badge> },
              { header: "", cell: (x) => x.status === "pending" ? (
                <span className="flex gap-2">
                  <Button onClick={() => setTarget({ pay: x, approve: true })}>Approve</Button>
                  <Button variant="secondary" onClick={() => setTarget({ pay: x, approve: false })}>Reject</Button>
                </span>
              ) : null },
            ]} />
            <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Card>

      <div className="mt-5">
        <Card title="Who has subscribed" actions={
          <Select aria-label="Filter companies" value={view} onChange={(e) => setView(e.target.value)} className="w-auto">
            <option value="">All companies</option><option value="active">Subscribed</option><option value="trial">On trial</option><option value="grace">Payment due</option><option value="expired">Expired</option><option value="restricted">Restricted</option>
          </Select>
        }>
          {companies.error ? <ErrorNote error={companies.error} onRetry={companies.reload} /> : !companies.data ? <Spinner /> : !rows.length ? <Empty>No companies here.</Empty> : (
            <Table rows={rows} rowKey={(c) => c.id} columns={[
              { header: "Company", cell: (c) => <span className="font-medium text-slate-900">{c.name}{c.admin_email ? <span className="block text-xs font-normal text-slate-500">{c.admin_email}</span> : null}</span> },
              { header: "Plan", cell: (c) => (c.plan_code ? titleCase(c.plan_code) : "—") },
              { header: "Status", cell: (c) => <Badge tone={STATE_TONE[c.subscription_state as keyof typeof STATE_TONE] ?? "slate"}>{STATE_LABEL[c.subscription_state] ?? c.subscription_state}</Badge> },
              { header: "Runs until", cell: (c) => <span>{c.subscription_ends_at ? formatDateTime(c.subscription_ends_at) : "—"}{c.subscription_days_left && ["trial", "active"].includes(c.subscription_state) ? <span className="block text-xs text-slate-500">{days(c.subscription_days_left)} left</span> : null}</span> },
            ]} />
          )}
          <p className="mt-3 text-xs text-slate-500">To limit a company that has not paid, open Companies and choose Restrict.</p>
        </Card>
      </div>

      <div className="mt-5">
        <Card title="Plans and prices">
          {plans.error ? <ErrorNote error={plans.error} onRetry={plans.reload} /> : !plans.data ? <Spinner /> : (
            <Table rows={plans.data.items} rowKey={(p) => p.code} columns={[
              { header: "Plan", cell: (p) => <span className="font-medium text-slate-900">{p.name}</span> },
              { header: "Monthly", align: "right", cell: (p) => formatKobo(p.monthly_kobo) },
              { header: "Yearly", align: "right", cell: (p) => formatKobo(p.yearly_kobo) },
              { header: "Staff", cell: (p) => (p.max_users ? `Up to ${p.max_users}` : "Unlimited") },
              { header: "On offer", cell: (p) => <Badge tone={p.is_active ? "green" : "slate"}>{p.is_active ? "Yes" : "Hidden"}</Badge> },
              { header: "", cell: (p) => <Button variant="secondary" onClick={() => setEditing(p)}>Edit</Button> },
            ]} />
          )}
        </Card>
      </div>

      <div className="mt-5">
        <Card title="Payment account and timing" actions={<Button variant="secondary" onClick={() => setEditSettings(true)} disabled={!s}>Edit</Button>}>
          {settings.error ? <ErrorNote error={settings.error} onRetry={settings.reload} /> : !s ? <Spinner /> : (
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-slate-500">Bank</dt><dd className="text-slate-900">{s.bank_name ?? "—"}</dd></div>
              <div><dt className="text-slate-500">Account number</dt><dd className="font-mono text-slate-900">{s.account_number ?? "—"}</dd></div>
              <div><dt className="text-slate-500">Account name</dt><dd className="text-slate-900">{s.account_name ?? "—"}</dd></div>
              <div><dt className="text-slate-500">Free trial for new companies</dt><dd className="text-slate-900">{s.trial_days} days</dd></div>
              <div><dt className="text-slate-500">Grace period after a plan ends</dt><dd className="text-slate-900">{s.grace_days} days, then the account is read-only</dd></div>
            </dl>
          )}
        </Card>
      </div>

      {target ? (
        <Modal title={target.approve ? `Approve ${target.pay.company_name}'s payment?` : "Reject this payment?"} onClose={() => (busy ? undefined : close())}>
          <p className="text-sm text-slate-600">
            {target.approve
              ? `Approve only after ${formatKobo(target.pay.amount_kobo)} with reference ${target.pay.reference} is really in your account. The company's plan is extended straight away.`
              : "The company is told the payment was not accepted. Their plan does not change."}
          </p>
          <div className="mt-4">
            <Field label="Note (optional)" hint="The company can see this.">{(id) => <Input id={id} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
          </div>
          {error ? <p role="alert" className="mt-3 text-sm text-red-600">{error}</p> : null}
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={close} disabled={busy}>Cancel</Button>
            <Button variant={target.approve ? "primary" : "danger"} onClick={() => void confirm()} disabled={busy}>{busy ? "Saving…" : target.approve ? "Approve payment" : "Reject payment"}</Button>
          </div>
        </Modal>
      ) : null}
      {editing ? <PlanModal plan={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); plans.reload(); }} /> : null}
      {editSettings && s ? <SettingsModal current={s} onClose={() => setEditSettings(false)} onSaved={() => { setEditSettings(false); settings.reload(); }} /> : null}
    </>
  );
}

function PlanModal({ plan, onClose, onSaved }: { plan: Plan; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(plan.name);
  const [monthly, setMonthly] = useState(naira(plan.monthly_kobo));
  const [yearly, setYearly] = useState(naira(plan.yearly_kobo));
  const [users, setUsers] = useState(plan.max_users ? String(plan.max_users) : "");
  const [perks, setPerks] = useState(plan.perks);
  const [active, setActive] = useState(plan.is_active);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const m = nairaToKobo(monthly);
  const y = nairaToKobo(yearly);
  const n = users.trim() === "" ? null : Number(users);
  const valid = !!name.trim() && !!m && m > 0 && !!y && y > 0 && (n === null || (Number.isInteger(n) && n > 0));

  async function save() {
    setBusy(true); setError(null);
    try {
      await patch(`subscription/admin/plans/${plan.code}`, { name: name.trim(), monthly_kobo: m, yearly_kobo: y, max_users: n, perks: perks.trim(), is_active: active });
      onSaved();
    } catch (e) { setError(e instanceof ApiError ? e.message : "Could not save the plan."); }
    finally { setBusy(false); }
  }
  return (
    <Modal title={`Edit ${plan.name}`} onClose={() => (busy ? undefined : onClose())}>
      <div className="space-y-3">
        <Field label="Plan name">{(id) => <Input id={id} maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <MoneyField label="Price per month" value={monthly} onChange={setMonthly} />
          <MoneyField label="Price per year" value={yearly} onChange={setYearly} hint="Twelve months would be shown as a saving." />
        </div>
        <Field label="Staff accounts allowed" hint="Leave empty for unlimited. Only applies once a company has paid.">
          {(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" value={users} onChange={(e) => setUsers(e.target.value.replace(/\D/g, ""))} />}
        </Field>
        <Field label="Short description">{(id) => <Input id={id} maxLength={160} value={perks} onChange={(e) => setPerks(e.target.value)} />}</Field>
        <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} /> Show this plan to companies</label>
      </div>
      {error ? <p role="alert" className="mt-3 text-sm text-red-600">{error}</p> : null}
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button onClick={() => void save()} disabled={busy || !valid}>{busy ? "Saving…" : "Save plan"}</Button>
      </div>
    </Modal>
  );
}

function SettingsModal({ current, onClose, onSaved }: { current: Settings; onClose: () => void; onSaved: () => void }) {
  const [bank, setBank] = useState(current.bank_name ?? "");
  const [number, setNumber] = useState(current.account_number ?? "");
  const [holder, setHolder] = useState(current.account_name ?? "");
  const [grace, setGrace] = useState(String(current.grace_days));
  const [trial, setTrial] = useState(String(current.trial_days));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errs, setErrs] = useState<Record<string, string>>({});

  async function save() {
    setBusy(true); setError(null); setErrs({});
    try {
      await patch("subscription/admin/settings", {
        bank_name: bank.trim() || null, account_number: number.trim() || null, account_name: holder.trim() || null,
        grace_days: Number(grace), trial_days: Number(trial),
      });
      onSaved();
    } catch (e) {
      const f = fieldErrors(e);
      if (Object.keys(f).length) setErrs(f); else setError(e instanceof ApiError ? e.message : "Could not save.");
    } finally { setBusy(false); }
  }
  return (
    <Modal title="Payment account and timing" onClose={() => (busy ? undefined : onClose())}>
      <div className="space-y-3">
        <BankField value={bank} onChange={setBank} />
        <Field label="Account number" error={errs.account_number} hint="10 digits.">
          {(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" maxLength={10} autoComplete="off" value={number} onChange={(e) => setNumber(e.target.value.replace(/\D/g, ""))} />}
        </Field>
        <Field label="Account name">{(id) => <Input id={id} maxLength={120} value={holder} onChange={(e) => setHolder(e.target.value)} />}</Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Free trial (days)" error={errs.trial_days} hint="For companies approved from now on.">{(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" value={trial} onChange={(e) => setTrial(e.target.value.replace(/\D/g, ""))} />}</Field>
          <Field label="Grace period (days)" error={errs.grace_days} hint="Full access with a warning, after a plan ends.">{(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" value={grace} onChange={(e) => setGrace(e.target.value.replace(/\D/g, ""))} />}</Field>
        </div>
      </div>
      {error ? <p role="alert" className="mt-3 text-sm text-red-600">{error}</p> : null}
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button onClick={() => void save()} disabled={busy || grace === "" || trial === ""}>{busy ? "Saving…" : "Save"}</Button>
      </div>
    </Modal>
  );
}
