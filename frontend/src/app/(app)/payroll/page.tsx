"use client";

import { useState } from "react";

import { BankField } from "@/components/bank-field";
import { MoneyField } from "@/components/wallet-parts";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Spinner, Stat, Table } from "@/components/ui";
import { ApiError, get, patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { downloadText, toCsv } from "@/lib/csv";
import { formatDateTime, formatKobo, nairaToKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Employee { id: number; full_name: string; job_title: string | null; bank_name: string; account_number: string; account_name: string; monthly_salary_kobo: number; is_active: boolean }
interface Preview { period: string; employee_count: number; total_kobo: number; already_paid: boolean; balance_kobo: number }
interface Run { id: number; period: string; employee_count: number; total_kobo: number; paid_by: string; created_at: string }
interface RunDetail extends Run { payslips: { id: number; full_name: string; bank_name: string; account_number: string; account_name: string; amount_kobo: number }[] }

function thisMonth(): string {
  const d = new Date(Date.now() + 60 * 60 * 1000); // Lagos time
  return d.toISOString().slice(0, 7);
}
function monthName(period: string): string {
  const [y, m] = period.split("-");
  return new Date(Date.UTC(Number(y), Number(m) - 1, 1)).toLocaleString("en-NG", { month: "long", year: "numeric", timeZone: "UTC" });
}
const msg = (e: unknown, f: string) => (e instanceof ApiError ? e.message : f);

export default function PayrollPage() {
  const { can } = useAuth();
  const manage = can("payroll:manage");
  const [period, setPeriod] = useState(thisMonth);
  const [editing, setEditing] = useState<Employee | "new" | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const staff = useGet<{ items: Employee[] }>("payroll/employees");
  const preview = useGet<Preview>(/^\d{4}-\d{2}$/.test(period) ? "payroll/preview" : null, { period });
  const runs = useGet<{ items: Run[] }>("payroll/runs");

  function refresh() { staff.reload(); preview.reload(); runs.reload(); }

  async function pay() {
    setBusy(true);
    setError(null);
    try {
      const run = await post<Run>("payroll/runs", { period });
      setConfirm(false);
      setFlash(`Paid ${run.employee_count} staff, ${formatKobo(run.total_kobo)} in total, for ${monthName(period)}.`);
      refresh();
    } catch (e) {
      setError(msg(e, "Payroll did not go through."));
    } finally {
      setBusy(false);
    }
  }

  async function download(run: Run) {
    try {
      const d = await get<RunDetail>(`payroll/runs/${run.id}`);
      const rows: (string | number)[][] = [["Name", "Bank", "Account number", "Account name", "Amount (NGN)", "Narration"]];
      for (const s of d.payslips) rows.push([s.full_name, s.bank_name, s.account_number, s.account_name, (s.amount_kobo / 100).toFixed(2), `Salary ${d.period}`]);
      downloadText(`payout-list-${d.period}.csv`, toCsv(rows));
    } catch (e) {
      setFlash(msg(e, "Could not prepare the payout list."));
    }
  }

  const p = preview.data;
  const short = p ? p.total_kobo > p.balance_kobo : false;
  return (
    <>
      <PageHeader title="Staff pay" subtitle="Keep each person's salary and bank account, then pay everyone for the month from your wallet in one step."
        actions={manage ? <Button onClick={() => setEditing("new")}>Add staff</Button> : undefined} />
      {flash ? <p role="status" className="mb-4 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{flash}</p> : null}

      <Card title="Pay staff" className="mb-5">
        <div className="space-y-4 p-4">
          <Field label="Month to pay">{(id) => <Input id={id} type="month" value={period} max={thisMonth()} onChange={(e) => { setPeriod(e.target.value); setFlash(null); }} />}</Field>
          {preview.error ? <ErrorNote error={preview.error} onRetry={preview.reload} /> : !p ? <Spinner /> : (
            <>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Stat label="Staff to pay" value={p.employee_count} />
                <Stat label="Total" value={formatKobo(p.total_kobo)} />
                <Stat label="Wallet balance" value={formatKobo(p.balance_kobo)} tone={short ? "red" : undefined} sub={short ? `Short by ${formatKobo(p.total_kobo - p.balance_kobo)}` : undefined} />
              </div>
              {p.already_paid ? <p className="rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-700">Staff were already paid for {monthName(period)}.</p> : null}
              {short && !p.already_paid ? <p className="text-sm text-red-700">Your wallet needs more money first. Open Wallet and choose Add money.</p> : null}
              {manage ? <Button onClick={() => { setError(null); setConfirm(true); }} disabled={p.already_paid || short || p.employee_count === 0}>Pay all staff</Button> : null}
              {p.employee_count === 0 ? <p className="text-sm text-slate-600">Add at least one active person below to run payroll.</p> : null}
            </>
          )}
        </div>
      </Card>

      <Card title="Staff on payroll" className="mb-5">
        {staff.error ? <ErrorNote error={staff.error} onRetry={staff.reload} /> : staff.loading && !staff.data ? <Spinner /> : !staff.data?.items.length ? <Empty>No staff yet. Add the first person.</Empty> : (
          <Table rows={staff.data.items} rowKey={(e) => e.id} columns={[
            { header: "Name", cell: (e) => <span className="font-medium text-slate-900">{e.full_name}{e.job_title ? <span className="block text-xs font-normal text-slate-500">{e.job_title}</span> : null}</span> },
            { header: "Bank account", cell: (e) => <span>{e.bank_name} {e.account_number}<span className="block text-xs text-slate-500">{e.account_name}</span></span> },
            { header: "Monthly pay", align: "right", cell: (e) => formatKobo(e.monthly_salary_kobo) },
            { header: "Status", cell: (e) => <Badge tone={e.is_active ? "green" : "slate"}>{e.is_active ? "Paid monthly" : "Stopped"}</Badge> },
            { header: "", cell: (e) => manage ? <Button variant="secondary" onClick={() => setEditing(e)}>Edit</Button> : null },
          ]} />
        )}
      </Card>

      <Card title="Past payroll">
        {runs.error ? <ErrorNote error={runs.error} onRetry={runs.reload} /> : !runs.data?.items.length ? <Empty>No payroll has been run yet.</Empty> : (
          <Table rows={runs.data.items} rowKey={(r) => r.id} columns={[
            { header: "Month", cell: (r) => <span className="font-medium text-slate-900">{monthName(r.period)}</span> },
            { header: "Staff", align: "right", cell: (r) => r.employee_count },
            { header: "Total", align: "right", cell: (r) => formatKobo(r.total_kobo) },
            { header: "Paid by", cell: (r) => <span>{r.paid_by}<span className="block text-xs text-slate-500">{formatDateTime(r.created_at)}</span></span> },
            { header: "", cell: (r) => <Button variant="secondary" onClick={() => download(r)}>Payout list</Button> },
          ]} />
        )}
      </Card>

      {confirm && p ? (
        <Modal title={`Pay staff for ${monthName(period)}?`} onClose={busy ? () => undefined : () => setConfirm(false)}>
          <p className="text-sm text-slate-600">
            {formatKobo(p.total_kobo)} will leave your wallet now to pay {p.employee_count} {p.employee_count === 1 ? "person" : "people"}. A month can be paid only once, so check the list first. Afterwards, download the payout list to send each person their money.
          </p>
          {error ? <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirm(false)} disabled={busy} autoFocus>Cancel</Button>
            <Button onClick={pay} disabled={busy}>{busy ? "Paying…" : `Pay ${formatKobo(p.total_kobo)}`}</Button>
          </div>
        </Modal>
      ) : null}
      {editing ? <EmployeeDialog employee={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); refresh(); }} /> : null}
    </>
  );
}

function EmployeeDialog({ employee, onClose, onSaved }: { employee: Employee | null; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ full_name: employee?.full_name ?? "", job_title: employee?.job_title ?? "", bank_name: employee?.bank_name ?? "", account_number: employee?.account_number ?? "", account_name: employee?.account_name ?? "" });
  const [salary, setSalary] = useState(employee ? String(employee.monthly_salary_kobo / 100) : "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const kobo = nairaToKobo(salary);
  const valid = f.full_name.trim() && f.bank_name.trim().length >= 2 && /^\d{10}$/.test(f.account_number) && f.account_name.trim() && kobo !== null && kobo > 0;
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  async function save(body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      if (employee) await patch(`payroll/employees/${employee.id}`, body);
      else await post("payroll/employees", body);
      onSaved();
    } catch (e) {
      setError(msg(e, "Could not save."));
      setBusy(false);
    }
  }
  const body = () => ({ full_name: f.full_name.trim(), job_title: f.job_title.trim() || null, bank_name: f.bank_name.trim(), account_number: f.account_number, account_name: f.account_name.trim(), monthly_salary_kobo: kobo });

  return (
    <Modal title={employee ? "Edit staff" : "Add staff"} onClose={busy ? () => undefined : onClose}>
      <div className="space-y-3">
        <Field label="Full name">{(id) => <Input id={id} maxLength={120} value={f.full_name} onChange={set("full_name")} />}</Field>
        <Field label="Job title (optional)">{(id) => <Input id={id} maxLength={80} value={f.job_title} onChange={set("job_title")} />}</Field>
        <MoneyField label="Monthly pay" value={salary} onChange={setSalary} error={salary && !kobo ? "Enter a valid amount, like 80,000." : undefined} />
        <BankField value={f.bank_name} onChange={(bank_name) => setF({ ...f, bank_name })} />
        <Field label="Account number" hint="10 digits" error={f.account_number && !/^\d{10}$/.test(f.account_number) ? "Account numbers have 10 digits." : undefined}>
          {(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" maxLength={10} value={f.account_number} onChange={(e) => setF({ ...f, account_number: e.target.value.replace(/\D/g, "") })} />}
        </Field>
        <Field label="Account name">{(id) => <Input id={id} maxLength={120} value={f.account_name} onChange={set("account_name")} />}</Field>
        {error ? <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
      </div>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        {employee ? <Button variant="secondary" onClick={() => save({ is_active: !employee.is_active })} disabled={busy}>{employee.is_active ? "Stop paying" : "Pay again"}</Button> : null}
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button onClick={() => save(body())} disabled={busy || !valid}>{busy ? "Saving…" : "Save"}</Button>
      </div>
    </Modal>
  );
}
