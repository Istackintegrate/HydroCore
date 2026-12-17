"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Logo } from "@/components/logo";
import { PasswordInput } from "@/components/password-input";
import { Button, Field, Input } from "@/components/ui";

export default function RegisterPage() {
  const router = useRouter();
  const [company, setCompany] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const passwordOk = password.length >= 12 && /[A-Za-z]/.test(password) && /\d/.test(password);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const reg = await fetch("/bff/companies/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ company_name: company.trim(), full_name: name.trim(), email: email.trim(), password }),
      });
      if (!reg.ok) {
        const body = await reg.json().catch(() => null);
        setError(body?.error?.message ?? "Could not create the company. Please try again.");
        return;
      }
      const login = await fetch("/bff/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });
      router.replace(login.ok ? "/dashboard" : "/login");
    } catch {
      setError("Could not reach the server. Check your connection.");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-white p-6">
      <div className="w-full max-w-md">
        <Link href="/" aria-label="Stokvia home"><Logo /></Link>
        <h1 className="mt-8 text-3xl font-bold text-slate-900">Set up your company</h1>
        <p className="mb-6 mt-1 text-sm text-slate-500">Your stock, suppliers and staff stay private to your company.</p>
        <form onSubmit={submit} className="space-y-4 rounded-2xl bg-white p-6 shadow-lg shadow-slate-200/70 ring-1 ring-slate-200" noValidate>
          {error ? <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}
          <Field label="Company name">{(id) => <Input id={id} required maxLength={120} autoComplete="organization" value={company} onChange={(e) => setCompany(e.target.value)} />}</Field>
          <Field label="Your full name">{(id) => <Input id={id} required maxLength={120} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />}</Field>
          <Field label="Work email">{(id) => <Input id={id} type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
          <Field label="Password" hint="At least 12 characters, with letters and numbers.">
            {(id, d) => <PasswordInput id={id} aria-describedby={d} required autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />}
          </Field>
          <Button type="submit" className="w-full" disabled={pending || company.trim().length < 2 || name.trim().length < 2 || !email || !passwordOk}>
            {pending ? "Creating your company…" : "Create company"}
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-500">Already have an account? <Link href="/login" className="font-medium text-brand-700 hover:underline">Sign in</Link></p>
      </div>
    </main>
  );
}
