"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Aurora } from "@/components/aurora";
import { Logo } from "@/components/logo";
import { StockPanel } from "@/components/stock-panel";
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
      <section className="relative hidden overflow-hidden border-r border-slate-200 p-12 lg:flex lg:flex-col lg:justify-between">
        <Aurora />
        <Link href="/" aria-label="Stokvia home" className="relative z-10"><Logo /></Link>
        <div className="relative z-10 max-w-md">
          <h2 className="font-display text-4xl font-bold leading-tight text-brand-950">Your stockroom, in numbers you can trust.</h2>
          <div className="mt-10">
            <StockPanel />
          </div>
        </div>
        <p className="relative z-10 text-sm text-slate-600">Made by Istack Integrated Solutions Ltd.</p>
      </section>

      <section className="flex min-h-screen items-center justify-center bg-white p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <Link href="/" aria-label="Stokvia home"><Logo /></Link>
          </div>
          <h1 className="text-3xl font-bold text-slate-900">Welcome back</h1>
          <p className="mb-6 mt-1 text-sm text-slate-500">Sign in to your stockroom.</p>
          <form onSubmit={submit} className="space-y-4 rounded-2xl bg-white p-6 shadow-lg shadow-slate-200/70 ring-1 ring-slate-200" noValidate>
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
                  <Input id={id} type={showPassword ? "text" : "password"} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} disabled={needOtp} className="pr-12" />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-pressed={showPassword}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute inset-y-0 right-0 flex items-center rounded-r-lg px-3 text-slate-500 hover:text-brand-700"
                  >
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      {showPassword ? (
                        <>
                          <path d="M17.9 17.9A10.1 10.1 0 0 1 12 20C5 20 1.5 12 1.5 12a18 18 0 0 1 4.6-5.9M9.9 4.2A9.6 9.6 0 0 1 12 4c7 0 10.5 8 10.5 8a18 18 0 0 1-2.2 3.4M1 1l22 22" />
                          <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
                        </>
                      ) : (
                        <>
                          <path d="M1.5 12S5 4 12 4s10.5 8 10.5 8S19 20 12 20 1.5 12 1.5 12z" />
                          <circle cx="12" cy="12" r="3" />
                        </>
                      )}
                    </svg>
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
          <p className="mt-6 text-center text-sm text-slate-500">New here? <Link href="/register" className="font-medium text-brand-700 hover:underline">Register your company</Link></p>
          <p className="mt-4 text-center text-xs text-slate-500 lg:hidden">Istack Integrated Solutions Ltd.</p>
        </div>
      </section>
    </main>
  );
}
