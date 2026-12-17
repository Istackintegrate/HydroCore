"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Logo } from "@/components/logo";
import { Button, Field, Input } from "@/components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [showPassword, setShowPassword] = useState(false);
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
    <main className="min-h-screen lg:grid lg:grid-cols-[1.05fr_1fr]">
      <section className="relative hidden overflow-hidden bg-brand-600 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div aria-hidden="true" className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-white/10" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-brand-800/60" />
        <div className="relative">
          <Logo light />
        </div>
        <div className="relative max-w-md">
          <h2 className="text-4xl font-bold leading-tight tracking-tight">Know exactly what you have, and what is running low.</h2>
          <ul className="mt-8 space-y-4 text-brand-100">
            {["Live stock levels with low-stock alerts", "Purchasing, production and sales in one place", "Role-based access with a full audit trail"].map((t) => (
              <li key={t} className="flex items-start gap-3">
                <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" className="mt-0.5 shrink-0 text-white">
                  <circle cx="10" cy="10" r="10" fill="currentColor" fillOpacity=".2" />
                  <path d="m6 10.3 2.7 2.6L14 7.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                <span>{t}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-sm text-brand-200">Istack Integrated Solutions Ltd.</p>
      </section>

      <section className="flex min-h-screen items-center justify-center bg-[#f5f7fb] p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <Logo />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Welcome back</h1>
          <p className="mb-6 mt-1 text-sm text-slate-500">Sign in to manage your inventory.</p>
          <form onSubmit={submit} className="space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200/80" noValidate>
            {error ? (
              <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
                {error}
              </p>
            ) : null}
            <Field label="Email">
              {(id) => <Input id={id} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} disabled={needOtp} />}
            </Field>
            <Field label="Password">
              {(id) => (
                <div className="relative">
                  <Input id={id} type={showPassword ? "text" : "password"} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} disabled={needOtp} className="pr-16" />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-pressed={showPassword}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute inset-y-0 right-0 flex items-center rounded-r-lg px-3 text-xs font-medium text-brand-700 hover:text-brand-900"
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              )}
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
          <p className="mt-6 text-center text-xs text-slate-500 lg:hidden">Istack Integrated Solutions Ltd.</p>
        </div>
      </section>
    </main>
  );
}
