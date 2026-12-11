"use client";

import { useState } from "react";

import { Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Pager, Spinner, Table } from "@/components/ui";
import type { Page } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Audit { id: number; actor_id: number | null; action: string; entity: string; entity_id: string | null; before_json: string | null; after_json: string | null; ip: string | null; request_id: string | null; created_at: string }

function pretty(s: string | null) {
  if (!s) return "—";
  try { return JSON.stringify(JSON.parse(s), null, 2); } catch { return s; }
}

export default function AuditPage() {
  const [page, setPage] = useState(1);
  const [entity, setEntity] = useState("");
  const [open, setOpen] = useState<Audit | null>(null);
  const valid = entity === "" || /^[a-z_]+$/.test(entity);
  const { data, error, loading, reload } = useGet<Page<Audit>>("audit-logs", { page, page_size: 30, entity: valid ? entity : "" });
  return (
    <>
      <PageHeader title="Audit log" subtitle="Every change, newest first. Records cannot be edited or deleted here." />
      <Card>
        <div className="mb-3 max-w-xs"><Field label="Entity" error={valid ? undefined : "Lowercase letters and underscores only"} hint="e.g. sales_orders, users, materials">{(id, d) => <Input id={id} aria-describedby={d} value={entity} onChange={(e) => { setEntity(e.target.value.trim()); setPage(1); }} />}</Field></div>
        {error ? <ErrorNote error={error} onRetry={reload} /> : loading && !data ? <Spinner /> : !data?.items.length ? <Empty>No audit records.</Empty> : (
          <>
            <Table rows={data.items} rowKey={(a) => a.id} onRowClick={setOpen} columns={[
              { header: "When", cell: (a) => formatDateTime(a.created_at) }, { header: "Action", cell: (a) => a.action }, { header: "Entity", cell: (a) => `${a.entity}${a.entity_id ? ` #${a.entity_id}` : ""}` }, { header: "By user", cell: (a) => (a.actor_id ? `#${a.actor_id}` : "system") }, { header: "IP", cell: (a) => a.ip ?? "—" },
            ]} />
            <Pager page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {open ? (
        <Modal title={`${open.action} · ${open.entity}${open.entity_id ? ` #${open.entity_id}` : ""}`} onClose={() => setOpen(null)}>
          <p className="mb-3 text-xs text-slate-500">{formatDateTime(open.created_at)} · request {open.request_id ?? "—"}</p>
          <h3 className="text-sm font-semibold">Before</h3><pre className="mb-3 max-h-48 overflow-auto rounded bg-slate-50 p-2 text-xs">{pretty(open.before_json)}</pre>
          <h3 className="text-sm font-semibold">After</h3><pre className="max-h-48 overflow-auto rounded bg-slate-50 p-2 text-xs">{pretty(open.after_json)}</pre>
        </Modal>
      ) : null}
    </>
  );
}
