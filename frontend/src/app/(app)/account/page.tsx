"use client";

import QRCode from "qrcode";
import { useEffect, useState } from "react";

import { FormModal } from "@/components/form";
import { Badge, Button, Card, ErrorNote, PageHeader } from "@/components/ui";
import { ApiError, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { titleCase } from "@/lib/format";

export default function AccountPage() {
  const { user, refresh, logout } = useAuth();
  const [enroll, setEnroll] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [changing, setChanging] = useState(false);
  const [code, setCode] = useState("");
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (!enroll) return setQr(null);
    let live = true;
    QRCode.toDataURL(enroll.otpauth_uri, { margin: 1, width: 192 }).then((u) => live && setQr(u)).catch(() => live && setQr(null));
    return () => { live = false; };
  }, [enroll]);

  async function start() {
    setError(null);
    try { setEnroll(await post("auth/mfa/enroll")); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not start setup."); }
  }
  async function confirm() {
    setError(null); setConfirming(true);
    try { await post("auth/mfa/confirm", { code }); setEnroll(null); setCode(""); await refresh(); await logout(); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not confirm the code."); } finally { setConfirming(false); }
  }

  return (
    <>
      <PageHeader title="My account" subtitle={`${user.full_name} · ${user.email} · ${titleCase(user.role)}`} />
      {error ? <div className="mb-4"><ErrorNote error={new Error(error)} /></div> : null}
      <Card title="Two-factor authentication">
        <div className="flex items-center justify-between">
          <p className="text-sm text-slate-600">{user.mfa_enabled ? "Sign-in asks for a code from your authenticator app." : "Add a second step at sign-in using an authenticator app. Staff and security administration require it."}</p>
          {user.mfa_enabled ? <Badge tone="green">On</Badge> : <Button onClick={start}>Set up</Button>}
        </div>
        {enroll ? (
          <div className="mt-4 space-y-3 border-t border-slate-100 pt-4 text-sm">
            <p>1. Scan this code with your authenticator app (or enter the key by hand).</p>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            {qr ? <img src={qr} alt="QR code for your authenticator app" width={192} height={192} className="rounded border border-slate-200" /> : null}
            <p className="break-all font-mono text-xs text-slate-700">Key: {enroll.secret}</p>
            <p>2. Enter the 6-digit code it shows. You will then sign in again with a code.</p>
            <div className="flex max-w-xs gap-2">
              <input aria-label="6-digit code" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} className="block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-slate-300 focus:ring-1 focus:ring-slate-400" />
              <Button onClick={confirm} disabled={code.length !== 6 || confirming}>{confirming ? "Checking…" : "Confirm"}</Button>
            </div>
          </div>
        ) : null}
      </Card>
      <Card title="Password" className="mt-6"><div className="flex items-center justify-between"><p className="text-sm text-slate-600">Changing your password signs you out of your other sessions.</p><Button variant="secondary" onClick={() => setChanging(true)}>Change password</Button></div></Card>
      {changing ? <FormModal title="Change password" onClose={() => setChanging(false)} fields={[
        { name: "current_password", label: "Current password", type: "password", required: true }, { name: "new_password", label: "New password", type: "password", required: true, hint: "At least 12 characters with letters and digits." },
      ]} onSubmit={async (p) => { await post("auth/password", p); }} /> : null}
    </>
  );
}
