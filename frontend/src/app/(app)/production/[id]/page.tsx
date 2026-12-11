"use client";

import Link from "next/link";
import { use, useState, type FormEvent } from "react";

import { FormModal } from "@/components/form";
import { StatusBadge } from "@/components/status";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Select, Spinner, Stat, Table } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, formatKobo, formatNumber, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { fromX100, toX100 } from "@/lib/quality";

interface Test { id: number; ph_x100: number; tds_mg_l: number; turbidity_x100: number; residual_chlorine_x100: number | null; coliform_present: boolean; passed: boolean; failures: string[]; notes: string | null; created_at: string }
interface Batch {
  id: number; batch_number: string; product_name: string; production_date: string; shift: string; machine: string | null; status: string;
  planned_bags: number; bags_produced: number | null; rejected_sachets: number | null; sachets_per_bag: number; sachets_produced: number | null; loose_sachets: number | null;
  material_cost_kobo: number; rejection_reason: string | null; supervisor_id: number | null; decided_at: string | null;
  materials_consumed: Array<{ material_id: number; material_name: string; unit: string; quantity: number; unit_cost_kobo: number }>;
  quality_tests: Test[];
}

type Mode = "complete" | "test" | "reject" | "cancel" | null;

export default function BatchPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can, user } = useAuth();
  const { data: b, error, reload } = useGet<Batch>(`production/batches/${id}`);
  const [mode, setMode] = useState<Mode>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!b) return <Spinner />;

  async function act(path: string, body?: unknown) {
    setActionError(null);
    try { await post(`production/batches/${id}/${path}`, body); reload(); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Action failed."); }
  }
  // The API lists tests oldest first; approval depends on the latest one.
  const tests = [...b.quality_tests].sort((x, y) => y.id - x.id);
  const latest = tests[0];
  const ranBy = b.supervisor_id === user.id;
  const canApprove = b.status === "completed" && can("quality:approve");

  return (
    <>
      <PageHeader title={b.batch_number} subtitle={`${b.product_name} · ${formatDate(b.production_date)} · ${titleCase(b.shift)} shift${b.machine ? ` · ${b.machine}` : ""}`} actions={
        <>
          <Link href="/production" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All batches</Link>
          {can("production:write") && (b.status === "planned" || b.status === "in_progress") ? <Button variant="secondary" onClick={() => setMode("cancel")}>Cancel batch</Button> : null}
          {can("production:write") && b.status === "planned" ? <Button onClick={() => act("start")}>Start</Button> : null}
          {can("production:write") && b.status === "in_progress" ? <Button onClick={() => setMode("complete")}>Complete and record output</Button> : null}
          {can("quality:write") && b.status === "completed" ? <Button variant="secondary" onClick={() => setMode("test")}>Record quality test</Button> : null}
          {canApprove ? <><Button variant="danger" onClick={() => setMode("reject")}>Reject</Button><Button onClick={() => act("approve")} disabled={!latest?.passed || ranBy} title={!latest?.passed ? "Needs a passing quality test" : ranBy ? "Whoever ran the batch cannot approve it" : undefined}>Approve to stock</Button></> : null}
        </>
      } />
      {actionError ? <div className="mb-4"><ErrorNote error={new Error(actionError)} /></div> : null}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Status" value={<StatusBadge status={b.status === "completed" ? "awaiting_qc" : b.status} />} />
        <Stat label="Planned" value={`${formatNumber(b.planned_bags)} bags`} />
        <Stat label="Produced" value={b.bags_produced === null ? "—" : `${formatNumber(b.bags_produced)} bags`} sub={b.loose_sachets ? `${b.loose_sachets} loose sachets · ${formatNumber(b.rejected_sachets)} rejected` : b.rejected_sachets ? `${formatNumber(b.rejected_sachets)} rejected sachets` : undefined} />
        <Stat label="Material cost" value={formatKobo(b.material_cost_kobo)} />
      </div>
      {b.rejection_reason ? <p className="mt-4 rounded-md bg-red-50 px-4 py-3 text-sm text-red-700">Rejected: {b.rejection_reason}</p> : null}
      {b.status === "completed" && !latest ? <p className="mt-4 rounded-md bg-amber-50 px-4 py-3 text-sm text-amber-800">Awaiting a water quality test before this batch can be approved.</p> : null}
      {b.status === "completed" && ranBy && canApprove ? <p className="mt-4 text-sm text-slate-600">You ran this batch, so another quality officer must approve it.</p> : null}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Materials consumed">{b.materials_consumed.length === 0 ? <Empty>None recorded yet.</Empty> : <Table rows={b.materials_consumed} rowKey={(m) => m.material_id} columns={[{ header: "Material", cell: (m) => m.material_name }, { header: "Used", align: "right", cell: (m) => `${formatNumber(m.quantity)} ${m.unit}` }, { header: "Cost", align: "right", cell: (m) => formatKobo(m.quantity * m.unit_cost_kobo) }]} />}</Card>
        <Card title="Quality tests">
          {tests.length === 0 ? <Empty>No tests recorded.</Empty> : (
            <ul className="space-y-3">
              {tests.map((t) => (
                <li key={t.id} className="rounded-md bg-slate-50 p-3 text-sm">
                  <div className="flex items-center justify-between"><span className="text-slate-500">{formatDateTime(t.created_at)}</span>{t.passed ? <Badge tone="green">Passed</Badge> : <Badge tone="red">Failed</Badge>}</div>
                  <p className="mt-1 text-slate-700">pH {fromX100(t.ph_x100)} · TDS {t.tds_mg_l} mg/L · Turbidity {fromX100(t.turbidity_x100)} NTU{t.residual_chlorine_x100 !== null ? ` · Chlorine ${fromX100(t.residual_chlorine_x100)} mg/L` : ""} · Coliform {t.coliform_present ? "present" : "absent"}</p>
                  {t.failures.length ? <p className="mt-1 text-red-700">{t.failures.join("; ")}</p> : null}
                  {t.notes ? <p className="mt-1 text-slate-500">{t.notes}</p> : null}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      {mode === "complete" ? <CompleteModal batch={b} onClose={() => setMode(null)} onDone={reload} /> : null}
      {mode === "test" ? <TestModal batchId={b.id} onClose={() => setMode(null)} onDone={reload} /> : null}
      {mode === "reject" ? <FormModal title="Reject batch" intro="Nothing from this batch will enter stock." submitLabel="Reject batch" onClose={() => setMode(null)} fields={[{ name: "reason", label: "Reason", type: "text", required: true }]} onSubmit={async (p) => { await post(`production/batches/${id}/reject`, p); reload(); }} /> : null}
      {mode === "cancel" ? <FormModal title="Cancel batch" submitLabel="Cancel batch" onClose={() => setMode(null)} fields={[{ name: "reason", label: "Reason", type: "text", required: true }]} onSubmit={async (p) => { await post(`production/batches/${id}/cancel`, p); reload(); }} /> : null}
    </>
  );
}

function CompleteModal({ batch, onClose, onDone }: { batch: Batch; onClose: () => void; onDone: () => void }) {
  const mats = useGet<{ items: Array<{ id: number; name: string; unit: string; balance: number }> }>("materials", { page_size: 100 });
  const [produced, setProduced] = useState("");
  const [rejected, setRejected] = useState("0");
  const [lines, setLines] = useState([{ material_id: "", qty: "" }]);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const p = Number(produced);
  const bags = Number.isInteger(p) && p >= 0 ? Math.floor((p - (Number(rejected) || 0)) / batch.sachets_per_bag) : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const r = Number(rejected);
    if (!Number.isInteger(p) || p < 0 || !Number.isInteger(r) || r < 0) return setError("Sachet counts must be whole numbers.");
    if (r > p) return setError("Rejected sachets cannot exceed sachets produced.");
    const used = lines.filter((l) => l.material_id || l.qty).map((l) => ({ material_id: Number(l.material_id), quantity: Number(l.qty) }));
    if (used.some((l) => !l.material_id || !Number.isInteger(l.quantity) || l.quantity < 1)) return setError("Each material line needs a material and a whole quantity above zero.");
    setPending(true);
    try { await post(`production/batches/${batch.id}/complete`, { sachets_produced: p, rejected_sachets: r, materials: used }); onDone(); onClose(); } catch (err) { setError(err instanceof ApiError ? err.message : "Could not complete the batch."); } finally { setPending(false); }
  }
  return (
    <Modal title="Complete batch" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Sachets produced *">{(i) => <Input id={i} inputMode="numeric" value={produced} onChange={(e) => setProduced(e.target.value)} />}</Field>
          <Field label="Rejected sachets">{(i) => <Input id={i} inputMode="numeric" value={rejected} onChange={(e) => setRejected(e.target.value)} />}</Field>
        </div>
        {bags !== null ? <p className="text-sm text-slate-600">≈ {formatNumber(bags)} bags at {batch.sachets_per_bag} sachets per bag (the server calculates the final figure).</p> : null}
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-slate-700">Materials used (deducted from stock)</legend>
          {lines.map((l, i) => (
            <div key={i} className="flex gap-2">
              <Select aria-label={`Material, line ${i + 1}`} value={l.material_id} onChange={(e) => setLines((ls) => ls.map((x, j) => (j === i ? { ...x, material_id: e.target.value } : x)))}><option value="">Select…</option>{mats.data?.items.map((m) => <option key={m.id} value={m.id}>{m.name} ({formatNumber(m.balance)} {m.unit})</option>)}</Select>
              <Input aria-label={`Quantity, line ${i + 1}`} className="w-28" inputMode="numeric" placeholder="Qty" value={l.qty} onChange={(e) => setLines((ls) => ls.map((x, j) => (j === i ? { ...x, qty: e.target.value } : x)))} />
              {lines.length > 1 ? <Button type="button" variant="ghost" aria-label={`Remove line ${i + 1}`} onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))}>✕</Button> : null}
            </div>
          ))}
          <Button type="button" variant="secondary" onClick={() => setLines((ls) => [...ls, { material_id: "", qty: "" }])}>Add material</Button>
        </fieldset>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Complete batch"}</Button></div>
      </form>
    </Modal>
  );
}

function TestModal({ batchId, onClose, onDone }: { batchId: number; onClose: () => void; onDone: () => void }) {
  const [v, setV] = useState({ ph: "", tds: "", turb: "", cl: "", notes: "" });
  const [coliform, setColiform] = useState("false");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const ph = toX100(v.ph), turb = toX100(v.turb), cl = v.cl.trim() ? toX100(v.cl) : undefined, tds = Number(v.tds);
    if (ph === null || ph > 1400) return setError("pH must be between 0 and 14, e.g. 7.2.");
    if (turb === null) return setError("Enter turbidity in NTU, e.g. 0.8.");
    if (cl === null) return setError("Chlorine must be a number in mg/L, e.g. 0.3, or left empty.");
    if (!Number.isInteger(tds) || tds < 0) return setError("TDS must be a whole number in mg/L.");
    setPending(true);
    try { await post(`production/batches/${batchId}/quality-tests`, { ph_x100: ph, tds_mg_l: tds, turbidity_x100: turb, residual_chlorine_x100: cl, coliform_present: coliform === "true", notes: v.notes.trim() || undefined }); onDone(); onClose(); } catch (err) { setError(err instanceof ApiError ? err.message : "Could not record the test."); } finally { setPending(false); }
  }
  return (
    <Modal title="Record water quality test" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
        <p className="text-sm text-slate-600">Pass or fail is decided by the server from the configured limits.</p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="pH *">{(i) => <Input id={i} inputMode="decimal" value={v.ph} onChange={set("ph")} />}</Field>
          <Field label="TDS (mg/L) *">{(i) => <Input id={i} inputMode="numeric" value={v.tds} onChange={set("tds")} />}</Field>
          <Field label="Turbidity (NTU) *">{(i) => <Input id={i} inputMode="decimal" value={v.turb} onChange={set("turb")} />}</Field>
          <Field label="Residual chlorine (mg/L)">{(i) => <Input id={i} inputMode="decimal" value={v.cl} onChange={set("cl")} />}</Field>
        </div>
        <Field label="Coliform present?">{(i) => <Select id={i} value={coliform} onChange={(e) => setColiform(e.target.value)}><option value="false">No</option><option value="true">Yes</option></Select>}</Field>
        <Field label="Notes">{(i) => <Input id={i} value={v.notes} onChange={set("notes")} />}</Field>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" disabled={pending}>{pending ? "Saving…" : "Record test"}</Button></div>
      </form>
    </Modal>
  );
}
