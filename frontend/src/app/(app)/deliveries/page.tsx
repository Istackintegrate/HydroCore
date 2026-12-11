"use client";

import { useState } from "react";

import { FormModal } from "@/components/form";
import { StatusBadge } from "@/components/status";
import { Button, Card, Empty, ErrorNote, Modal, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { ApiError, post, type Page } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Delivery { id: number; delivery_number: string; order_id: number; order_number: string; customer_name: string | null; status: string; destination: string; scheduled_for: string; driver_id: number | null; vehicle_id: number | null }
interface Detail extends Delivery { plate_number: string | null; driver_name: string | null; dispatched_at: string | null; delivered_at: string | null; received_by_name: string | null; notes: string | null }
interface Vehicle { id: number; plate_number: string; description: string | null; capacity_bags: number | null; is_active: boolean }
interface Driver { id: number; full_name: string; phone: string | null; is_active: boolean }

export default function DeliveriesPage() {
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [scheduling, setScheduling] = useState(false);
  const [adding, setAdding] = useState<"vehicle" | "driver" | null>(null);
  const list = useGet<Page<Delivery>>("distribution/deliveries", { page, page_size: 25, status });
  const vehicles = useGet<{ items: Vehicle[] }>("distribution/vehicles");
  const drivers = useGet<{ items: Driver[] }>("distribution/drivers");
  const orders = useGet<Page<{ id: number; order_number: string; customer_name: string | null }>>(scheduling ? "sales-orders" : null, { status: "confirmed", page_size: 100 });
  const write = can("distribution:write");

  return (
    <>
      <PageHeader title="Deliveries" subtitle="Schedule, dispatch and confirm deliveries of confirmed orders." actions={write ? <><Button variant="secondary" onClick={() => setAdding("vehicle")}>Add vehicle</Button><Button variant="secondary" onClick={() => setAdding("driver")}>Add driver</Button><Button onClick={() => setScheduling(true)}>Schedule delivery</Button></> : null} />
      <Card>
        <div className="mb-3 max-w-xs"><Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{["scheduled", "dispatched", "delivered", "failed", "cancelled"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select></div>
        {list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty>No deliveries.</Empty> : (
          <>
            <Table rows={list.data.items} rowKey={(d) => d.id} onRowClick={(d) => setOpen(d.id)} columns={[
              { header: "Delivery", cell: (d) => <span className="font-medium">{d.delivery_number}</span> }, { header: "Order", cell: (d) => d.order_number }, { header: "Customer", cell: (d) => d.customer_name ?? "Walk-in" },
              { header: "Destination", cell: (d) => d.destination }, { header: "Scheduled", cell: (d) => formatDate(d.scheduled_for) }, { header: "Status", cell: (d) => <StatusBadge status={d.status} /> },
            ]} />
            <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Vehicles">{!vehicles.data ? <Spinner /> : vehicles.data.items.length === 0 ? <Empty>No vehicles.</Empty> : <Table rows={vehicles.data.items} rowKey={(v) => v.id} columns={[{ header: "Plate", cell: (v) => v.plate_number }, { header: "Description", cell: (v) => v.description ?? "—" }, { header: "Capacity", align: "right", cell: (v) => (v.capacity_bags ? `${v.capacity_bags} bags` : "—") }]} />}</Card>
        <Card title="Drivers">{!drivers.data ? <Spinner /> : drivers.data.items.length === 0 ? <Empty>No drivers.</Empty> : <Table rows={drivers.data.items} rowKey={(d) => d.id} columns={[{ header: "Name", cell: (d) => d.full_name }, { header: "Phone", cell: (d) => d.phone ?? "—" }]} />}</Card>
      </div>
      {open !== null ? <DeliveryModal id={open} write={write} vehicles={vehicles.data?.items ?? []} drivers={drivers.data?.items ?? []} onClose={() => setOpen(null)} onChanged={list.reload} /> : null}
      {scheduling && orders.data ? <FormModal title="Schedule delivery" onClose={() => setScheduling(false)} fields={[
        { name: "order_id", label: "Confirmed order", type: "select", required: true, asNumber: true, options: orders.data.items.map((o) => ({ value: String(o.id), label: `${o.order_number} · ${o.customer_name ?? "Walk-in"}` })) },
        { name: "destination", label: "Destination", type: "text", required: true },
        { name: "scheduled_for", label: "Date", type: "date", required: true },
        { name: "vehicle_id", label: "Vehicle", type: "select", asNumber: true, options: (vehicles.data?.items ?? []).filter((v) => v.is_active).map((v) => ({ value: String(v.id), label: v.plate_number })) },
        { name: "driver_id", label: "Driver", type: "select", asNumber: true, options: (drivers.data?.items ?? []).filter((d) => d.is_active).map((d) => ({ value: String(d.id), label: d.full_name })) },
      ]} onSubmit={async (p) => { await post("distribution/deliveries", p); list.reload(); }} /> : null}
      {adding === "vehicle" ? <FormModal title="Add vehicle" onClose={() => setAdding(null)} fields={[{ name: "plate_number", label: "Plate number", type: "text", required: true }, { name: "description", label: "Description", type: "text" }, { name: "capacity_bags", label: "Capacity (bags)", type: "number", min: 1 }]} onSubmit={async (p) => { await post("distribution/vehicles", p); vehicles.reload(); }} /> : null}
      {adding === "driver" ? <FormModal title="Add driver" onClose={() => setAdding(null)} fields={[{ name: "full_name", label: "Full name", type: "text", required: true }, { name: "phone", label: "Phone", type: "text" }, { name: "licence_number", label: "Licence number", type: "text" }]} onSubmit={async (p) => { await post("distribution/drivers", p); drivers.reload(); }} /> : null}
    </>
  );
}

function DeliveryModal({ id, write, vehicles, drivers, onClose, onChanged }: { id: number; write: boolean; vehicles: Vehicle[]; drivers: Driver[]; onClose: () => void; onChanged: () => void }) {
  const { data: d, error, reload } = useGet<Detail>(`distribution/deliveries/${id}`);
  const [mode, setMode] = useState<"assign" | "deliver" | "fail" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const changed = () => { reload(); onChanged(); };
  async function setStatus(status: string, extra: Record<string, unknown> = {}) {
    setActionError(null);
    try { await post(`distribution/deliveries/${id}/status`, { status, ...extra }); changed(); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Action failed."); }
  }
  return (
    <Modal title={d ? `Delivery ${d.delivery_number}` : "Delivery"} onClose={onClose}>
      {error ? <ErrorNote error={error} onRetry={reload} /> : !d ? <Spinner /> : (
        <div className="space-y-4 text-sm">
          {actionError ? <ErrorNote error={new Error(actionError)} /> : null}
          <dl className="grid grid-cols-2 gap-3">
            <div><dt className="text-slate-500">Order</dt><dd>{d.order_number}</dd></div><div><dt className="text-slate-500">Status</dt><dd><StatusBadge status={d.status} /></dd></div>
            <div><dt className="text-slate-500">Customer</dt><dd>{d.customer_name ?? "Walk-in"}</dd></div><div><dt className="text-slate-500">Destination</dt><dd>{d.destination}</dd></div>
            <div><dt className="text-slate-500">Vehicle</dt><dd>{d.plate_number ?? "Not assigned"}</dd></div><div><dt className="text-slate-500">Driver</dt><dd>{d.driver_name ?? "Not assigned"}</dd></div>
            <div><dt className="text-slate-500">Scheduled</dt><dd>{formatDate(d.scheduled_for)}</dd></div><div><dt className="text-slate-500">Dispatched</dt><dd>{formatDateTime(d.dispatched_at)}</dd></div>
            {d.delivered_at ? <><div><dt className="text-slate-500">Delivered</dt><dd>{formatDateTime(d.delivered_at)}</dd></div><div><dt className="text-slate-500">Received by</dt><dd>{d.received_by_name ?? "—"}</dd></div></> : null}
          </dl>
          {d.notes ? <p className="text-slate-600">Notes: {d.notes}</p> : null}
          {write ? (
            <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
              {["scheduled", "dispatched"].includes(d.status) ? <Button variant="secondary" onClick={() => setMode("assign")}>Assign</Button> : null}
              {d.status === "scheduled" ? <><Button variant="secondary" onClick={() => setStatus("cancelled")}>Cancel</Button><Button onClick={() => setStatus("dispatched")} disabled={!d.vehicle_id || !d.driver_id} title={!d.vehicle_id || !d.driver_id ? "Assign a vehicle and driver first" : undefined}>Dispatch</Button></> : null}
              {d.status === "dispatched" ? <><Button variant="secondary" onClick={() => setMode("fail")}>Mark failed</Button><Button onClick={() => setMode("deliver")}>Confirm delivered</Button></> : null}
              {d.status === "failed" ? <Button variant="secondary" onClick={() => setStatus("scheduled")}>Reschedule</Button> : null}
            </div>
          ) : null}
          {mode === "assign" ? <FormModal title="Assign vehicle and driver" onClose={() => setMode(null)} fields={[
            { name: "vehicle_id", label: "Vehicle", type: "select", asNumber: true, initial: d.vehicle_id ? String(d.vehicle_id) : "", options: vehicles.filter((v) => v.is_active).map((v) => ({ value: String(v.id), label: v.plate_number })) },
            { name: "driver_id", label: "Driver", type: "select", asNumber: true, initial: d.driver_id ? String(d.driver_id) : "", options: drivers.filter((x) => x.is_active).map((x) => ({ value: String(x.id), label: x.full_name })) },
          ]} onSubmit={async (p) => { await post(`distribution/deliveries/${id}/assign`, p); changed(); }} /> : null}
          {mode === "deliver" ? <FormModal title="Confirm delivery" onClose={() => setMode(null)} fields={[{ name: "received_by_name", label: "Received by", type: "text", required: true }, { name: "notes", label: "Notes", type: "text" }]} onSubmit={async (p) => { await post(`distribution/deliveries/${id}/status`, { status: "delivered", ...p }); changed(); }} /> : null}
          {mode === "fail" ? <FormModal title="Mark delivery failed" onClose={() => setMode(null)} fields={[{ name: "notes", label: "What happened", type: "text", required: true }]} onSubmit={async (p) => { await post(`distribution/deliveries/${id}/status`, { status: "failed", ...p }); changed(); }} /> : null}
        </div>
      )}
    </Modal>
  );
}
