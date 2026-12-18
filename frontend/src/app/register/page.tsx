"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Aurora } from "@/components/aurora";
import { Logo } from "@/components/logo";
import { LogoPicker } from "@/components/logo-picker";
import { PasswordInput } from "@/components/password-input";
import { Button, Field, Input, Select } from "@/components/ui";

const TYPES = [
  ["limited_company", "Limited company (RC number)"],
  ["business_name", "Registered business name (BN number)"],
  ["incorporated_trustees", "Incorporated trustees (IT number)"],
  ["other", "Other"],
] as const;

interface Form {
  company_name: string; rc_number: string; business_type: string; industry: string; address: string; city: string;
  state: string; phone: string; website: string; tin: string; description: string; contact_name: string;
  contact_role: string; email: string; password: string; referral: string; confirm: boolean;
}
const EMPTY: Form = {
  company_name: "", rc_number: "", business_type: "limited_company", industry: "", address: "", city: "", state: "",
  phone: "", website: "", tin: "", description: "", contact_name: "", contact_role: "", email: "", password: "",
  referral: "", confirm: false,
};

export default function RegisterPage() {
  const [f, setF] = useState<Form>(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState(false);
  const [logo, setLogo] = useState<string | null>(null);
  const set = <K extends keyof Form>(k: K) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));

  const passwordOk = f.password.length >= 12 && /[A-Za-z]/.test(f.password) && /\d/.test(f.password);
  const ready =
    f.company_name.trim().length >= 2 && f.rc_number.trim().length >= 3 && f.industry.trim().length >= 2 &&
    f.address.trim().length >= 5 && f.city.trim().length >= 2 && f.state.trim().length >= 2 && f.phone.trim().length >= 7 &&
    f.description.trim().length >= 20 && f.contact_name.trim().length >= 2 && f.contact_role.trim().length >= 2 &&
    f.email.includes("@") && passwordOk && f.confirm;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const body = {
        company_name: f.company_name, rc_number: f.rc_number, business_type: f.business_type, industry: f.industry,
        address: f.address, city: f.city, state: f.state, phone: f.phone, description: f.description,
        contact_name: f.contact_name, contact_role: f.contact_role, email: f.email, password: f.password,
        confirm_accurate: f.confirm,
        ...(logo ? { logo } : {}),
        ...(f.website.trim() ? { website: f.website.trim() } : {}),
        ...(f.tin.trim() ? { tin: f.tin.trim() } : {}),
        ...(f.referral.trim() ? { referral: f.referral.trim() } : {}),
      };
      const res = await fetch("/bff/companies/apply", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (res.ok) {
        setDone(true);
        return;
      }
      const err = await res.json().catch(() => null);
      const first = err?.error?.details?.[0];
      setError(first ? `${first.field}: ${first.issue}` : (err?.error?.message ?? "Could not send your application. Please try again."));
    } catch {
      setError("Could not reach the server. Check your connection.");
    } finally {
      setPending(false);
    }
  }

  if (done) {
    return (
      <main className="relative flex min-h-screen items-center justify-center overflow-hidden p-6">
        <Aurora />
        <div className="relative w-full max-w-md rounded-2xl bg-white p-8 text-center shadow-2xl">
          <div className="mb-8 flex justify-center"><Link href="/" aria-label="HydroCore home"><Logo /></Link></div>
          <h1 className="text-3xl font-bold text-slate-900">Application received</h1>
          <p className="mt-3 text-slate-600">
            Thank you, {f.company_name}. We check every company before opening a workspace, so we will review the details you gave.
            Once approved, sign in with <span className="font-medium text-slate-900">{f.email}</span> and the password you just chose.
          </p>
          <p className="mt-3 text-sm text-slate-500">If you sign in before approval, you will see that your application is still under review.</p>
          <Link href="/login" className="mt-8 inline-block rounded-xl bg-brand-600 px-6 py-3 font-semibold text-white shadow-lg shadow-brand-600/30 hover:bg-brand-700">Go to sign in</Link>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen lg:grid lg:grid-cols-[0.85fr_1.4fr]">
      <aside className="relative hidden overflow-hidden p-12 lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:justify-between">
        <Aurora />
        <Link href="/" aria-label="HydroCore home" className="relative z-10"><Logo light /></Link>
        <div className="relative z-10 max-w-sm">
          <h2 className="font-display text-4xl font-bold leading-tight text-white">Built for companies that answer for their stock.</h2>
          <p className="mt-4 text-brand-100">Each company gets its own private workspace. We confirm every company is real before it joins.</p>
        </div>
        <p className="relative z-10 text-sm text-brand-200">Made by Istack Integrated Solutions Ltd.</p>
      </aside>
      <div className="bg-white px-6 py-10">
      <div className="mx-auto w-full max-w-2xl">
        <div className="lg:hidden"><Link href="/" aria-label="HydroCore home"><Logo /></Link></div>
        <h1 className="mt-8 text-3xl font-bold text-slate-900">Apply for your company workspace</h1>
        <p className="mb-6 mt-1 text-sm text-slate-500">
          We only open workspaces for real, registered businesses. Give us details we can check, and we will review them before you can sign in.
        </p>
        <form onSubmit={submit} className="space-y-8" noValidate>
          {error ? <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null}

          <fieldset className="space-y-4 rounded-2xl p-6 ring-1 ring-slate-200">
            <legend className="px-2 text-sm font-semibold text-slate-900">Your company</legend>
            <Field label="Registered company name">{(id) => <Input id={id} required maxLength={120} autoComplete="organization" value={f.company_name} onChange={set("company_name")} />}</Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Type of business">{(id) => <Select id={id} value={f.business_type} onChange={set("business_type")}>{TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>}</Field>
              <Field label="CAC registration number" hint="For example RC 1234567">{(id, d) => <Input id={id} aria-describedby={d} required maxLength={30} value={f.rc_number} onChange={set("rc_number")} />}</Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Industry">{(id) => <Input id={id} required maxLength={120} value={f.industry} onChange={set("industry")} />}</Field>
              <Field label="Tax ID (TIN), if you have one">{(id) => <Input id={id} maxLength={20} value={f.tin} onChange={set("tin")} />}</Field>
            </div>
            <Field label="Office address">{(id) => <Input id={id} required maxLength={200} autoComplete="street-address" value={f.address} onChange={set("address")} />}</Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="City or town">{(id) => <Input id={id} required maxLength={120} value={f.city} onChange={set("city")} />}</Field>
              <Field label="State">{(id) => <Input id={id} required maxLength={120} value={f.state} onChange={set("state")} />}</Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Company phone">{(id) => <Input id={id} type="tel" required autoComplete="tel" value={f.phone} onChange={set("phone")} />}</Field>
              <Field label="Website or social page, if any" hint="Start with https://">{(id, d) => <Input id={id} aria-describedby={d} type="url" maxLength={200} value={f.website} onChange={set("website")} />}</Field>
            </div>
            <Field label="What does your company do, and what will you use HydroCore for?" hint="At least 20 characters.">
              {(id, d) => <textarea id={id} aria-describedby={d} required maxLength={1000} rows={4} value={f.description} onChange={set("description")} className="block w-full rounded-lg border-0 bg-white px-3 py-2 text-sm text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-brand-500" />}
            </Field>
            <LogoPicker value={logo} onChange={setLogo} />
          </fieldset>

          <fieldset className="space-y-4 rounded-2xl p-6 ring-1 ring-slate-200">
            <legend className="px-2 text-sm font-semibold text-slate-900">You, and your sign-in</legend>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Your full name">{(id) => <Input id={id} required maxLength={120} autoComplete="name" value={f.contact_name} onChange={set("contact_name")} />}</Field>
              <Field label="Your role in the company">{(id) => <Input id={id} required maxLength={120} value={f.contact_role} onChange={set("contact_role")} />}</Field>
            </div>
            <Field label="Work email" hint="Use an address at your company, not a shared one.">{(id, d) => <Input id={id} aria-describedby={d} type="email" required autoComplete="username" value={f.email} onChange={set("email")} />}</Field>
            <Field label="Choose a password" hint="At least 12 characters, with letters and numbers.">
              {(id, d) => <PasswordInput id={id} aria-describedby={d} required autoComplete="new-password" value={f.password} onChange={set("password")} />}
            </Field>
            <Field label="Who told you about HydroCore? (optional)">{(id) => <Input id={id} maxLength={200} value={f.referral} onChange={set("referral")} />}</Field>
          </fieldset>

          <label className="flex items-start gap-3 text-sm text-slate-700">
            <input type="checkbox" checked={f.confirm} onChange={(e) => setF((p) => ({ ...p, confirm: e.target.checked }))} className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-600" />
            <span>I confirm that these details are true and that I am allowed to apply for this company.</span>
          </label>
          <Button type="submit" className="w-full" disabled={pending || !ready}>{pending ? "Sending…" : "Send application"}</Button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-500">Already approved? <Link href="/login" className="font-medium text-brand-700 hover:underline">Sign in</Link></p>
      </div>
      </div>
    </main>
  );
}
