"use client";

import Link from "next/link";
import { use, useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, PageHeader, Spinner, Table } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { RISK_TONE } from "@/lib/types/security";

interface Alert {
  id: number; rule: string; title: string; reason: string; recommended_action: string; risk_score: number; risk_level: string; status: string; affected_user_id: number | null; resource: string | null; created_at: string; resolved_at: string | null;
  events: Array<{ id: number; event_type: string; ip: string | null; created_at: string }>;
  actions: Array<{ id: number; action: string; target_ip: string | null; target_user_id: number | null; created_at: string; expires_at: string | null }>;
  notes: Array<{ id: number; author_id: number; note: string; created_at: string }>;
  timeline: Array<{ at: string; kind: string; summary: string }>;
}
interface Analysis { findings: string[]; recommended_action: string; ai_summary: string | null; mode: string; note: string | null }

export default function AlertPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can } = useAuth();
  const { data: a, error, reload } = useGet<Alert>(`security/alerts/${id}`);
  const [note, setNote] = useState(false);
  const [statusTo, setStatusTo] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const manage = can("security:manage");

  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!a) return <Spinner />;

  async function analyse() {
    setBusy(true); setActionError(null);
    try { setAnalysis(await post<Analysis>(`security/alerts/${id}/analysis`)); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Analysis failed."); } finally { setBusy(false); }
  }
  async function revoke() {
    if (!a?.affected_user_id) return;
    setActionError(null);
    try { await post(`security/users/${a.affected_user_id}/revoke-sessions`, { alert_id: a.id }); reload(); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Could not revoke sessions."); }
  }
  async function unlock() {
    if (!a?.affected_user_id) return;
    setActionError(null);
    try { await post(`security/users/${a.affected_user_id}/unlock`); reload(); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Could not unlock."); }
  }
  const transitions = ["open", "investigating", "resolved", "dismissed"].filter((s) => s !== a.status);

  return (
    <>
      <PageHeader title={a.title} subtitle={`${a.rule} · raised ${formatDateTime(a.created_at)}`} actions={
        <>
          <Link href="/security" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← Security centre</Link>
          <Button variant="secondary" onClick={analyse} disabled={busy}>{busy ? "Analysing…" : "Analyse"}</Button>
          {manage ? <Button variant="secondary" onClick={() => setNote(true)}>Add note</Button> : null}
        </>
      } />
      {actionError ? <div className="mb-4"><ErrorNote error={new Error(actionError)} /></div> : null}
      <Card>
        <div className="flex flex-wrap items-center gap-3"><Badge tone={RISK_TONE[a.risk_level] ?? "slate"}>{titleCase(a.risk_level)} · score {a.risk_score}</Badge><Badge>{titleCase(a.status)}</Badge>{a.resource ? <span className="text-sm text-slate-500">Resource: {a.resource}</span> : null}</div>
        <p className="mt-3 text-sm text-slate-700">{a.reason}</p>
        <p className="mt-2 rounded-md bg-sky-50 px-3 py-2 text-sm text-sky-800"><strong>Recommended:</strong> {a.recommended_action}</p>
        {manage ? (
          <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
            {transitions.map((s) => <Button key={s} variant="secondary" onClick={() => setStatusTo(s)}>Mark {s}</Button>)}
            {a.affected_user_id ? <><Button variant="secondary" onClick={unlock}>Unlock user #{a.affected_user_id}</Button><Button variant="danger" onClick={revoke}>Sign user #{a.affected_user_id} out everywhere</Button></> : null}
          </div>
        ) : null}
      </Card>
      {analysis ? (
        <Card title={`Analysis (${analysis.mode === "ai" ? "AI-assisted" : "rule engine"})`} className="mt-6">
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">{analysis.findings.map((f, i) => <li key={i}>{f}</li>)}</ul>
          {analysis.ai_summary ? <p className="mt-3 rounded-md bg-slate-50 p-3 text-sm text-slate-700">{analysis.ai_summary}</p> : null}
          {analysis.note ? <p className="mt-2 text-xs text-slate-500">{analysis.note}</p> : null}
        </Card>
      ) : null}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Timeline">{a.timeline.length === 0 ? <Empty>Nothing yet.</Empty> : <ol className="space-y-2 text-sm">{a.timeline.map((t, i) => <li key={i}><span className="text-xs text-slate-400">{formatDateTime(t.at)} · {titleCase(t.kind)}</span><br />{t.summary}</li>)}</ol>}</Card>
        <Card title="Investigation notes">{a.notes.length === 0 ? <Empty>No notes.</Empty> : <ul className="space-y-3 text-sm">{a.notes.map((n) => <li key={n.id} className="rounded-md bg-slate-50 p-3"><p>{n.note}</p><p className="mt-1 text-xs text-slate-400">User #{n.author_id} · {formatDateTime(n.created_at)}</p></li>)}</ul>}</Card>
      </div>
      <Card title="Related events" className="mt-6"><Table rows={a.events} rowKey={(e) => e.id} columns={[{ header: "When", cell: (e) => formatDateTime(e.created_at) }, { header: "Event", cell: (e) => e.event_type }, { header: "IP", cell: (e) => e.ip ?? "—" }]} /></Card>
      {note ? <FormModal title="Add investigation note" onClose={() => setNote(false)} fields={[{ name: "note", label: "Note", type: "textarea", required: true }]} onSubmit={async (p) => { await post(`security/alerts/${id}/notes`, p); reload(); }} /> : null}
      {statusTo ? <FormModal title={`Mark alert ${statusTo}`} submitLabel="Update status" onClose={() => setStatusTo(null)} fields={[{ name: "note", label: "Note", type: "text", hint: "Optional" }]} onSubmit={async (p) => { await post(`security/alerts/${id}/status`, { status: statusTo, ...p }); reload(); }} /> : null}
    </>
  );
}
