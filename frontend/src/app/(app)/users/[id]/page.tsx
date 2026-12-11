"use client";

import Link from "next/link";
import { use, useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, Empty, ErrorNote, Modal, PageHeader, Spinner, Table } from "@/components/ui";
import { ApiError, patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { ROLE_NAMES } from "@/lib/types/roles";

interface Detail {
  id: number; email: string; full_name: string; role: string; department: string | null; is_active: boolean; mfa_enabled: boolean; locked_until: string | null; last_login_at: string | null;
  login_history: Array<{ id: number; ip: string | null; success: boolean; reason: string | null; created_at: string }>;
  active_sessions: Array<{ id: string; ip: string | null; user_agent: string | null; mfa: boolean; created_at: string }>;
}

export default function UserPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { can, user: me } = useAuth();
  const { data: u, error, reload } = useGet<Detail>(`users/${id}`);
  const roles = useGet<{ items: Array<{ name: string; description: string; permissions: string[] }> }>("users/roles");
  const [mode, setMode] = useState<"edit" | "password" | "deactivate" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const manage = can("users:manage");
  const self = me.id === Number(id);

  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!u) return <Spinner />;
  const role = roles.data?.items.find((r) => r.name === u.role);

  async function run(path: string) {
    setActionError(null);
    try { await post(path); reload(); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Action failed."); }
  }
  async function setActive(active: boolean) {
    setActionError(null);
    try { await patch(`users/${id}`, { is_active: active }); setMode(null); reload(); } catch (e) { setActionError(e instanceof ApiError ? e.message : "Action failed."); setMode(null); }
  }

  return (
    <>
      <PageHeader title={u.full_name} subtitle={`${u.email} · ${titleCase(u.role)}${u.department ? ` · ${u.department}` : ""}`} actions={
        <>
          <Link href="/users" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All staff</Link>
          {manage ? <>
            <Button variant="secondary" onClick={() => setMode("edit")}>Edit</Button>
            <Button variant="secondary" onClick={() => setMode("password")}>Set password</Button>
            {can("security:manage") ? <Button variant="secondary" onClick={() => run(`security/users/${id}/unlock`)}>Unlock</Button> : null}
            {can("security:manage") ? <Button variant="secondary" onClick={() => run(`security/users/${id}/revoke-sessions`)}>Sign out everywhere</Button> : null}
            {u.is_active ? <Button variant="danger" onClick={() => setMode("deactivate")} disabled={self} title={self ? "You cannot deactivate your own account" : undefined}>Deactivate</Button> : <Button onClick={() => setActive(true)}>Reactivate</Button>}
          </> : null}
        </>
      } />
      {actionError ? <div className="mb-4"><ErrorNote error={new Error(actionError)} /></div> : null}
      <div className="flex flex-wrap gap-2">{u.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>}{u.mfa_enabled ? <Badge tone="green">2FA on</Badge> : <Badge tone="amber">2FA off</Badge>}{u.locked_until && u.locked_until > new Date().toISOString() ? <Badge tone="red">Locked until {formatDateTime(u.locked_until)}</Badge> : null}</div>
      {role ? <Card title={`Role: ${titleCase(role.name)}`} className="mt-4"><p className="text-sm text-slate-600">{role.description}</p><p className="mt-2 flex flex-wrap gap-1">{role.permissions.map((p) => <Badge key={p}>{p}</Badge>)}</p></Card> : null}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Active sessions">{u.active_sessions.length === 0 ? <Empty>No active sessions.</Empty> : <Table rows={u.active_sessions} rowKey={(s) => s.id} columns={[{ header: "Started", cell: (s) => formatDateTime(s.created_at) }, { header: "IP", cell: (s) => s.ip ?? "—" }, { header: "2FA", cell: (s) => (s.mfa ? "Yes" : "No") }]} />}</Card>
        <Card title="Recent sign-ins">{u.login_history.length === 0 ? <Empty>No sign-ins yet.</Empty> : <Table rows={u.login_history} rowKey={(l) => l.id} columns={[{ header: "When", cell: (l) => formatDateTime(l.created_at) }, { header: "IP", cell: (l) => l.ip ?? "—" }, { header: "Result", cell: (l) => (l.success ? <Badge tone="green">Success</Badge> : <Badge tone="red">{l.reason ? titleCase(l.reason) : "Failed"}</Badge>) }]} />}</Card>
      </div>
      {mode === "edit" ? <FormModal title="Edit staff account" intro={self ? "You cannot change your own role." : "Role changes are logged and raise a security alert."} onClose={() => setMode(null)} fields={[
        { name: "full_name", label: "Full name", type: "text", required: true, initial: u.full_name }, { name: "department", label: "Department", type: "text", initial: u.department ?? "" },
        ...(self ? [] : [{ name: "role", label: "Role", type: "select" as const, required: true, initial: u.role, options: ROLE_NAMES.map((r) => ({ value: r, label: titleCase(r) })) }]),
      ]} onSubmit={async (p) => { await patch(`users/${id}`, p); reload(); }} /> : null}
      {mode === "password" ? <FormModal title="Set a new password" intro="The person is signed out of every session." submitLabel="Set password" onClose={() => setMode(null)} fields={[{ name: "new_password", label: "New password", type: "password", required: true, hint: "At least 12 characters with letters and digits." }]} onSubmit={async (p) => { await post(`users/${id}/password`, p); reload(); }} /> : null}
      {mode === "deactivate" ? (
        <Modal title={`Deactivate ${u.full_name}?`} onClose={() => setMode(null)}>
          <p className="text-sm text-slate-600">They will no longer be able to sign in. Their history is kept.</p>
          <div className="mt-4 flex justify-end gap-2"><Button variant="secondary" onClick={() => setMode(null)}>Keep active</Button><Button variant="danger" onClick={() => setActive(false)}>Deactivate</Button></div>
        </Modal>
      ) : null}
    </>
  );
}
