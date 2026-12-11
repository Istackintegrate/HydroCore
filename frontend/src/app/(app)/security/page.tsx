"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Badge, Card, Empty, ErrorNote, PageHeader, Pager, Select, Spinner, Stat, Table } from "@/components/ui";
import type { Page } from "@/lib/api";
import { formatDateTime, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { RISK_TONE } from "@/lib/types/security";

interface Overview { status: string; open_alerts_by_level: Record<string, number>; last_24h: Record<string, number>; recent_actions: Array<{ id: number; action: string; target_ip: string | null; target_user_id: number | null; created_at: string; expires_at: string | null }>; generated_at: string }
interface Alert { id: number; rule: string; title: string; risk_score: number; risk_level: string; status: string; created_at: string }
interface Event { id: number; event_type: string; severity: string; user_id: number | null; ip: string | null; resource: string | null; created_at: string }

const STATUS_TONE: Record<string, "green" | "amber" | "red"> = { normal: "green", monitoring: "amber", suspicious: "amber", high_risk: "red", critical: "red" };

export default function SecurityPage() {
  const router = useRouter();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("open");
  const [level, setLevel] = useState("");
  const [epage, setEpage] = useState(1);
  const ov = useGet<Overview>("security/overview");
  const alerts = useGet<Page<Alert>>("security/alerts", { page, page_size: 15, status, risk_level: level });
  const events = useGet<Page<Event>>("security/events", { page: epage, page_size: 15 });
  return (
    <>
      <PageHeader title="Security centre" subtitle="Sign-ins, permission denials, stock adjustments and payments are scored by a rule engine. Automatic responses are temporary and reversible." />
      {ov.error ? <ErrorNote error={ov.error} onRetry={ov.reload} /> : !ov.data ? <Spinner /> : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Stat label="Status" value={<Badge tone={STATUS_TONE[ov.data.status] ?? "slate"}>{titleCase(ov.data.status)}</Badge>} />
          <Stat label="Open alerts" value={Object.values(ov.data.open_alerts_by_level).reduce((a, b) => a + b, 0)} sub={Object.entries(ov.data.open_alerts_by_level).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${k}`).join(", ") || "None open"} tone={(ov.data.open_alerts_by_level.high ?? 0) + (ov.data.open_alerts_by_level.critical ?? 0) > 0 ? "red" : undefined} />
          {Object.entries(ov.data.last_24h).slice(0, 2).map(([k, n]) => <Stat key={k} label={`${titleCase(k)} (24h)`} value={n} />)}
        </div>
      )}
      <Card title="Alerts" className="mt-6" actions={<div className="flex gap-2"><Select aria-label="Alert status" className="w-36" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">Any status</option>{["open", "investigating", "resolved", "dismissed"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select><Select aria-label="Risk level" className="w-36" value={level} onChange={(e) => { setLevel(e.target.value); setPage(1); }}><option value="">Any risk</option>{["critical", "high", "medium", "low", "informational"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select></div>}>
        {alerts.error ? <ErrorNote error={alerts.error} onRetry={alerts.reload} /> : !alerts.data ? <Spinner /> : alerts.data.items.length === 0 ? <Empty>No alerts match.</Empty> : (
          <>
            <Table rows={alerts.data.items} rowKey={(a) => a.id} onRowClick={(a) => router.push(`/security/${a.id}`)} columns={[
              { header: "Alert", cell: (a) => <span className="font-medium text-slate-900">{a.title}</span> }, { header: "Rule", cell: (a) => a.rule },
              { header: "Risk", cell: (a) => <Badge tone={RISK_TONE[a.risk_level] ?? "slate"}>{titleCase(a.risk_level)} · {a.risk_score}</Badge> },
              { header: "Status", cell: (a) => titleCase(a.status) }, { header: "Raised", cell: (a) => formatDateTime(a.created_at) },
            ]} />
            <Pager page={alerts.data.page} pageSize={alerts.data.page_size} total={alerts.data.total} onPage={setPage} />
          </>
        )}
      </Card>
      {ov.data?.recent_actions.length ? <Card title="Recent automatic responses" className="mt-6"><Table rows={ov.data.recent_actions} rowKey={(a) => a.id} columns={[{ header: "When", cell: (a) => formatDateTime(a.created_at) }, { header: "Action", cell: (a) => titleCase(a.action) }, { header: "Target", cell: (a) => a.target_ip ?? (a.target_user_id ? `User #${a.target_user_id}` : "—") }, { header: "Expires", cell: (a) => formatDateTime(a.expires_at) }]} /></Card> : null}
      <Card title="Recent events" className="mt-6">
        {events.error ? <ErrorNote error={events.error} onRetry={events.reload} /> : !events.data ? <Spinner /> : events.data.items.length === 0 ? <Empty>No events recorded.</Empty> : (
          <>
            <Table rows={events.data.items} rowKey={(e) => e.id} columns={[{ header: "When", cell: (e) => formatDateTime(e.created_at) }, { header: "Event", cell: (e) => e.event_type }, { header: "Severity", cell: (e) => <Badge tone={RISK_TONE[e.severity] ?? "slate"}>{titleCase(e.severity)}</Badge> }, { header: "User", cell: (e) => (e.user_id ? `#${e.user_id}` : "—") }, { header: "IP", cell: (e) => e.ip ?? "—" }]} />
            <Pager page={events.data.page} pageSize={events.data.page_size} total={events.data.total} onPage={setEpage} />
          </>
        )}
      </Card>
    </>
  );
}
