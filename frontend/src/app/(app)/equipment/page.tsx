"use client";

import { useState } from "react";

import { FormModal } from "@/components/form";
import { StatusBadge } from "@/components/status";
import { Badge, Button, Card, Empty, ErrorNote, Modal, PageHeader, Pager, Spinner, Table } from "@/components/ui";
import { post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, formatKobo, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

const KINDS = ["production_machine", "water_treatment", "storage_tank", "pump", "generator", "vehicle", "other"];
interface Equip { id: number; name: string; kind: string; serial_number: string | null; location: string | null; status: string; maintenance_interval_days: number | null; last_serviced_on: string | null }
interface Maint { id: number; kind: string; description: string; started_at: string; completed_at: string | null; downtime_minutes: number; cost_kobo: number; performed_by: string | null }

export default function EquipmentPage() {
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const list = useGet<Page<Equip>>("equipment", { page, page_size: 25 });
  const due = useGet<{ items: Array<{ id: number; name: string; due_on: string | null }> }>("equipment/maintenance-due");
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <PageHeader title="Equipment" subtitle="Machines, service schedules and breakdowns." actions={can("equipment:write") ? <Button onClick={() => setCreating(true)}>Register equipment</Button> : null} />
      {due.data?.items.length ? <div role="status" className="mb-4 rounded-md bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">Service due: {due.data.items.map((d) => `${d.name}${d.due_on ? ` (${formatDate(d.due_on)}${d.due_on < today ? ", overdue" : ""})` : ""}`).join("; ")}</div> : null}
      <Card>
        {list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty>No equipment registered.</Empty> : (
          <>
            <Table rows={list.data.items} rowKey={(e) => e.id} onRowClick={(e) => setOpen(e.id)} columns={[
              { header: "Name", cell: (e) => <span className="font-medium text-slate-900">{e.name}</span> }, { header: "Kind", cell: (e) => titleCase(e.kind) }, { header: "Location", cell: (e) => e.location ?? "—" },
              { header: "Last serviced", cell: (e) => formatDate(e.last_serviced_on) }, { header: "Interval", align: "right", cell: (e) => (e.maintenance_interval_days ? `${e.maintenance_interval_days} days` : "—") }, { header: "Status", cell: (e) => <StatusBadge status={e.status} /> },
            ]} />
            <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {creating ? <FormModal title="Register equipment" onClose={() => setCreating(false)} fields={[
        { name: "name", label: "Name", type: "text", required: true }, { name: "kind", label: "Kind", type: "select", required: true, options: KINDS.map((k) => ({ value: k, label: titleCase(k) })) },
        { name: "serial_number", label: "Serial number", type: "text" }, { name: "location", label: "Location", type: "text" },
        { name: "maintenance_interval_days", label: "Service every (days)", type: "number", min: 1, max: 3650 }, { name: "last_serviced_on", label: "Last serviced", type: "date" },
      ]} onSubmit={async (p) => { await post("equipment", p); list.reload(); due.reload(); }} /> : null}
      {open !== null ? <EquipmentModal id={open} canWrite={can("equipment:write")} onClose={() => setOpen(null)} onChanged={() => { list.reload(); due.reload(); }} /> : null}
    </>
  );
}

function EquipmentModal({ id, canWrite, onClose, onChanged }: { id: number; canWrite: boolean; onClose: () => void; onChanged: () => void }) {
  const { can } = useAuth();
  const { data: e, error, reload } = useGet<Equip & { maintenance: Maint[] }>(`equipment/${id}`);
  const cats = useGet<{ items: Array<{ id: number; name: string }> }>(canWrite && can("expenses:read") ? "expenses/categories" : null);
  const [mode, setMode] = useState<"record" | "complete" | null>(null);
  const [target, setTarget] = useState<number | null>(null);
  const changed = () => { reload(); onChanged(); };
  return (
    <Modal title={e?.name ?? "Equipment"} onClose={onClose}>
      {error ? <ErrorNote error={error} onRetry={reload} /> : !e ? <Spinner /> : (
        <div className="space-y-4 text-sm">
          <div className="flex items-center justify-between"><span className="text-slate-600">{titleCase(e.kind)}{e.serial_number ? ` · ${e.serial_number}` : ""}</span><StatusBadge status={e.status} /></div>
          {canWrite && e.status !== "retired" ? <div className="flex justify-end gap-2"><Button onClick={() => setMode("record")}>Record maintenance or breakdown</Button></div> : null}
          <h3 className="font-semibold text-slate-800">History</h3>
          {e.maintenance.length === 0 ? <Empty>No maintenance recorded.</Empty> : (
            <ul className="space-y-2">
              {e.maintenance.map((m) => (
                <li key={m.id} className="rounded-md bg-slate-50 p-3">
                  <div className="flex items-center justify-between"><span className="font-medium">{titleCase(m.kind)}</span>{m.completed_at ? <Badge tone="green">Closed</Badge> : <Badge tone="amber">Open</Badge>}</div>
                  <p className="text-slate-700">{m.description}</p>
                  <p className="text-xs text-slate-500">{formatDateTime(m.started_at)} · downtime {m.downtime_minutes} min · cost {formatKobo(m.cost_kobo)}{m.performed_by ? ` · ${m.performed_by}` : ""}</p>
                  {canWrite && !m.completed_at ? <Button className="mt-2" variant="secondary" onClick={() => { setTarget(m.id); setMode("complete"); }}>Close record</Button> : null}
                </li>
              ))}
            </ul>
          )}
          {mode === "record" ? <FormModal title="Record maintenance" onClose={() => setMode(null)} fields={[
            { name: "kind", label: "Type", type: "select", required: true, options: ["scheduled", "inspection", "repair", "breakdown"].map((k) => ({ value: k, label: titleCase(k) })) },
            { name: "description", label: "What was done or what failed", type: "text", required: true },
            { name: "completed", label: "Work finished?", type: "select", required: true, initial: "true", options: [{ value: "true", label: "Yes, completed" }, { value: "false", label: "No, still open" }] },
            { name: "downtime_minutes", label: "Downtime (minutes)", type: "number", min: 0 }, { name: "cost_kobo", label: "Cost", type: "kobo" },
            { name: "expense_category_id", label: "Post cost to expenses as", type: "select", asNumber: true, options: (cats.data?.items ?? []).map((c) => ({ value: String(c.id), label: c.name })) },
            { name: "performed_by", label: "Performed by", type: "text" },
          ]} onSubmit={async (p) => { await post(`equipment/${id}/maintenance`, { ...p, completed: p.completed === "true" }); changed(); }} /> : null}
          {mode === "complete" && target ? <FormModal title="Close maintenance record" onClose={() => setMode(null)} fields={[{ name: "downtime_minutes", label: "Total downtime (minutes)", type: "number", required: true, min: 0 }]} onSubmit={async (p) => { await post(`equipment/${id}/maintenance/${target}/complete`, p); changed(); }} /> : null}
        </div>
      )}
    </Modal>
  );
}
