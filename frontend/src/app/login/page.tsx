"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button, Field, Input } from "@/components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needOtp, setNeedOtp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const res = await fetch("/bff/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, ...(needOtp && otp ? { otp } : {}) }),
      });
      if (res.ok) {
        router.replace("/dashboard");
        return;
      }
      const body = await res.json().catch(() => null);
      const code: string | undefined = body?.error?.code;
      if (code === "MFA_REQUIRED") {
        setNeedOtp(true);
        setError(null);
      } else {
        setError(body?.error?.message ?? "Sign-in failed. Please try again.");
        if (code === "INVALID_MFA_CODE") setOtp("");
      }
    } catch {
      setError("Could not reach the server. Check your connection.");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-brand-50 to-slate-100 p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-brand-600 text-xl font-bold text-white">W</div>
          <h1 className="text-2xl font-semibold text-slate-900">WATERFLOW AI</h1>
          <p className="text-sm text-slate-500">Sachet water factory management</p>
        </div>
        <form onSubmit={submit} className="space-y-4 rounded-xl bg-white p-6 shadow-sm ring-1 ring-slate-200" noValidate>
          {error ? (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          ) : null}
          <Field label="Email">
            {(id) => <Input id={id} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} disabled={needOtp} />}
          </Field>
          <Field label="Password">
            {(id) => <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} disabled={needOtp} />}
          </Field>
          {needOtp ? (
            <Field label="Authenticator code" hint="Enter the 6-digit code from your authenticator app.">
              {(id, d) => (
                <Input id={id} aria-describedby={d} inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} autoFocus required value={otp} onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))} />
              )}
            </Field>
          ) : null}
          <Button type="submit" className="w-full" disabled={pending || !email || !password || (needOtp && otp.length !== 6)}>
            {pending ? "Signing in…" : needOtp ? "Verify and sign in" : "Sign in"}
          </Button>
          {needOtp ? (
            <Button type="button" variant="ghost" className="w-full" onClick={() => { setNeedOtp(false); setOtp(""); setError(null); }}>
              Use a different account
            </Button>
          ) : null}
        </form>
        <p className="mt-4 text-center text-xs text-slate-500">Istack Integrated Solutions Ltd.</p>
      </div>
    </main>
  );
}
