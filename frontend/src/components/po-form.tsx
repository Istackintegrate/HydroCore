"use client";

import { useState, type FormEvent } from "react";

import { Button, Field, Input, Modal, Select } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { formatKobo, nairaToKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";

export function PoForm({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const suppliers = useGet<{ items: Array<{ id: number; name: string; is_active: boolean }> }>("suppliers", { page_size: 100 });
  const materials = useGet<{ items: Array<{ id: number; name: string; unit: string; unit_cost_kobo: number; is_active: boolean }> }>("materials", { page_size: 100 });
  const [supplierId, setSupplierId] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState([{ material_id: "", qty: "", cost: "" }]);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const parsed = lines.map((l) => ({ material_id: Number(l.material_id), quantity: Number(l.qty), unit_cost_kobo: nairaToKobo(l.cost) }));
  const total = parsed.reduce((a, l) => a + (Number.isInteger(l.quantity) && l.unit_cost_kobo !== null ? l.quantity * l.unit_cost_kobo : 0), 0);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!supplierId) return setError("Choose a supplier.");
    if (parsed.some((l) => !l.material_id || !Number.isInteger(l.quantity) || l.quantity < 1 || l.unit_cost_kobo === null)) return setError("Each line needs a material, a whole quantity and a unit cost like 1250.50.");
    setPending(true);
    try {
      const po = await post<{ id: number }>("purchase-orders", { supplier_id: Number(supplierId), notes: notes.trim() || undefined, lines: parsed });
      onCreated(po.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the purchase order.");
    } finally {
      setPending(false);
    }
  }

  const set = (i: number, patch: Partial<(typeof lines)[number]>) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  return (
    <Modal title="New purchase order" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
        <Field label="Supplier *">{(id) => <Select id={id} value={supplierId} onChange={(e) => setSupplierId(e.target.value)}><option value="">Select…</option>{suppliers.data?.items.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>}</Field>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-slate-700">Materials</legend>
          {lines.map((l, i) => (
            <div key={i} className="grid grid-cols-[1fr_5rem_7rem_auto] gap-2">
              <Select aria-label={`Material, line ${i + 1}`} value={l.material_id} onChange={(e) => { const m = materials.data?.items.find((x) => String(x.id) === e.target.value); set(i, { material_id: e.target.value, cost: l.cost || (m ? String(m.unit_cost_kobo / 100) : "") }); }}>
                <option value="">Select…</option>{materials.data?.items.filter((m) => m.is_active).map((m) => <option key={m.id} value={m.id}>{m.name} ({m.unit})</option>)}
              </Select>
              <Input aria-label={`Quantity, line ${i + 1}`} inputMode="numeric" placeholder="Qty" value={l.qty} onChange={(e) => set(i, { qty: e.target.value })} />
              <Input aria-label={`Unit cost in naira, line ${i + 1}`} inputMode="decimal" placeholder="₦ each" value={l.cost} onChange={(e) => set(i, { cost: e.target.value })} />
              {lines.length > 1 ? <Button type="button" variant="ghost" aria-label={`Remove line ${i + 1}`} onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))}>✕</Button> : <span />}
            </div>
          ))}
          <Button type="button" variant="secondary" onClick={() => setLines((ls) => [...ls, { material_id: "", qty: "", cost: "" }])}>Add material</Button>
        </fieldset>
        <Field label="Notes">{(id) => <Input id={id} value={notes} onChange={(e) => setNotes(e.target.value)} />}</Field>
        <p className="text-right text-sm text-slate-600">Estimated total <span className="text-lg font-semibold text-slate-900">{formatKobo(total)}</span></p>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" disabled={pending}>{pending ? "Creating…" : "Create draft"}</Button></div>
      </form>
    </Modal>
  );
}
