"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { BankField } from "@/components/bank-field";
import { Badge, Button, Card, ErrorNote, Field, Input, PageHeader, Spinner } from "@/components/ui";
import { ApiError, del, patch, put } from "@/lib/api";
import { notifyCompanyChanged } from "@/lib/company";
import { useAuth } from "@/lib/auth";
import { titleCase } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Company { bank_name: string | null; account_number: string | null; account_name: string | null; logo: string | null; id: number; name: string; status: string; phone: string | null; address: string | null; city: string | null; state: string | null; website: string | null; about: string | null }

export default function SettingsPage() {
  const { user, can, refresh } = useAuth();
  const company = useGet<Company>("company");
  return (
    <>
      <PageHeader title="Settings" subtitle="Your profile, and your company's details." />
      <div className="grid gap-5 lg:grid-cols-2">
        <ProfileCard onSaved={refresh} />
        {company.error ? <ErrorNote error={company.error} onRetry={company.reload} /> : !company.data ? <Spinner /> : (
          <div className="space-y-5">
            <LogoCard logo={company.data.logo} name={company.data.name} canEdit={can("settings:manage")} onSaved={() => { company.reload(); notifyCompanyChanged(); }} />
            <CompanyCard company={company.data} canEdit={can("settings:manage")} onSaved={company.reload} />
          </div>
        )}
      </div>
      <Card title="Sign-in and security" className="mt-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-slate-600">Change your password or turn on two-step sign-in.</p>
          <div className="flex items-center gap-2">
            <Badge tone={user.mfa_enabled ? "green" : "amber"}>{user.mfa_enabled ? "Two-step is on" : "Two-step is off"}</Badge>
            <Link href="/account" className="rounded-lg bg-white px-3 py-2 text-sm font-medium text-slate-800 shadow-sm ring-1 ring-slate-300 hover:bg-slate-50">Open</Link>
          </div>
        </div>
      </Card>
    </>
  );
}

function useSave(path: string, onSaved: () => void | Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  async function save(body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await patch(path, body);
      await onSaved();
      setSaved(true);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save. Try again.");
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, saved, save };
}

function ProfileCard({ onSaved }: { onSaved: () => void | Promise<void> }) {
  const { user } = useAuth();
  const [name, setName] = useState(user.full_name);
  const [dept, setDept] = useState(user.department ?? "");
  const s = useSave("auth/profile", onSaved);
  const changed = name.trim() !== user.full_name || dept.trim() !== (user.department ?? "");
  function submit(e: FormEvent) {
    e.preventDefault();
    void s.save({ full_name: name.trim(), department: dept.trim() });
  }
  return (
    <Card title="My profile">
      <form onSubmit={submit} className="space-y-3" noValidate>
        <Field label="Full name">{(id) => <Input id={id} maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="Email" hint="Your sign-in email. Ask your admin if it must change.">{(id, d) => <Input id={id} aria-describedby={d} value={user.email} readOnly disabled />}</Field>
        <Field label="Role">{() => <span className="block py-2 text-sm text-slate-700">{titleCase(user.role)}</span>}</Field>
        <Field label="Department (optional)">{(id) => <Input id={id} maxLength={80} value={dept} onChange={(e) => setDept(e.target.value)} />}</Field>
        <Feedback error={s.error} saved={s.saved} />
        <Button type="submit" disabled={s.busy || !changed || !name.trim()}>{s.busy ? "Saving…" : "Save profile"}</Button>
      </form>
    </Card>
  );
}

function CompanyCard({ company, canEdit, onSaved }: { company: Company; canEdit: boolean; onSaved: () => void }) {
  const [f, setF] = useState({ name: company.name, phone: company.phone ?? "", address: company.address ?? "", city: company.city ?? "", state: company.state ?? "", website: company.website ?? "", about: company.about ?? "", bank_name: company.bank_name ?? "", account_number: company.account_number ?? "", account_name: company.account_name ?? "" });
  const s = useSave("company", onSaved);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  const changed = (Object.keys(f) as (keyof typeof f)[]).some((k) => f[k].trim() !== (company[k] ?? ""));
  function submit(e: FormEvent) {
    e.preventDefault();
    const body: Record<string, string | null> = {};
    for (const k of Object.keys(f) as (keyof typeof f)[]) body[k] = f[k].trim() || (k === "name" ? f[k] : null);
    void s.save(body);
  }
  const ro = !canEdit;
  return (
    <Card title="Company" actions={ro ? <Badge tone="slate">View only</Badge> : undefined}>
      <form onSubmit={submit} className="space-y-3" noValidate>
        <Field label="Company name">{(id) => <Input id={id} maxLength={120} value={f.name} onChange={set("name")} readOnly={ro} />}</Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Phone">{(id) => <Input id={id} inputMode="tel" maxLength={20} value={f.phone} onChange={set("phone")} readOnly={ro} />}</Field>
          <Field label="Website">{(id) => <Input id={id} maxLength={200} value={f.website} onChange={set("website")} readOnly={ro} />}</Field>
        </div>
        <Field label="Address">{(id) => <Input id={id} maxLength={200} value={f.address} onChange={set("address")} readOnly={ro} />}</Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="City">{(id) => <Input id={id} maxLength={120} value={f.city} onChange={set("city")} readOnly={ro} />}</Field>
          <Field label="State">{(id) => <Input id={id} maxLength={120} value={f.state} onChange={set("state")} readOnly={ro} />}</Field>
        </div>
        <Field label="About the business" hint="A line or two. Up to 500 characters.">
          {(id, d) => <textarea id={id} aria-describedby={d} rows={3} maxLength={500} value={f.about} onChange={set("about")} readOnly={ro} className="block w-full rounded-md border-0 px-3 py-2 text-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-brand-500" />}
        </Field>
        <fieldset className="space-y-3 rounded-lg border border-slate-200 p-3" disabled={ro}>
          <legend className="px-1 text-sm font-medium text-slate-700">Your bank account</legend>
          <p className="text-xs text-slate-500">Where your customers pay you. Stokvia does not hold your money. This account is shown on your invoices.</p>
          {ro ? (
            <p className="text-sm text-slate-700">{f.bank_name ? `${f.bank_name}, ${f.account_number}, ${f.account_name}` : "Not added yet."}</p>
          ) : (
            <>
              <BankField value={f.bank_name} onChange={(b) => setF((x) => ({ ...x, bank_name: b }))} />
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Account number" error={f.account_number && !/^\d{10}$/.test(f.account_number) ? "Enter the 10 digits." : undefined}>{(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" autoComplete="off" maxLength={10} value={f.account_number} onChange={(e) => setF((x) => ({ ...x, account_number: e.target.value.replace(/\D/g, "") }))} />}</Field>
                <Field label="Account name">{(id) => <Input id={id} maxLength={120} autoComplete="off" value={f.account_name} onChange={set("account_name")} />}</Field>
              </div>
            </>
          )}
        </fieldset>
        <Feedback error={s.error} saved={s.saved} />
        {canEdit ? <Button type="submit" disabled={s.busy || !changed || !f.name.trim() || (!!f.account_number && !/^\d{10}$/.test(f.account_number))}>{s.busy ? "Saving…" : "Save company"}</Button> : <p className="text-xs text-slate-500">Only an admin can change company details.</p>}
      </form>
    </Card>
  );
}

/** Shrinks a chosen picture to at most 256 px so it stays small, and returns it as a PNG data URL. */
async function shrink(file: File): Promise<string> {
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) throw new Error("Choose a PNG, JPEG or WebP picture.");
  if (file.size > 8_000_000) throw new Error("That picture is too large. Choose one under 8 MB.");
  const bmp = await createImageBitmap(file);
  const scale = Math.min(1, 256 / Math.max(bmp.width, bmp.height));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(bmp.width * scale));
  c.height = Math.max(1, Math.round(bmp.height * scale));
  c.getContext("2d")?.drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close();
  return c.toDataURL("image/png");
}

function LogoCard({ logo, name, canEdit, onSaved }: { logo: string | null; name: string; canEdit: boolean; onSaved: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  async function run(job: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await job();
      onSaved();
      setSaved(true);
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "Could not save the logo. Try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title="Company logo">
      <div className="flex flex-wrap items-center gap-4">
        <div className="grid h-20 w-20 shrink-0 place-items-center overflow-hidden rounded-xl bg-slate-50 ring-1 ring-slate-200">
          {logo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={logo} alt={`${name} logo`} className="h-full w-full object-contain" />
          ) : (
            <span className="px-2 text-center text-xs text-slate-500">No logo yet</span>
          )}
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          <p className="text-sm text-slate-600">Shows at the top of every page, next to notifications, and on your invoices.</p>
          {canEdit ? (
            <div className="flex flex-wrap gap-2">
              <input
                ref={input}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="sr-only"
                aria-label="Choose a logo picture"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (f) void run(async () => put("company/logo", { logo: await shrink(f) }));
                }}
              />
              <Button type="button" disabled={busy} onClick={() => input.current?.click()}>{busy ? "Saving…" : logo ? "Change logo" : "Upload logo"}</Button>
              {logo ? <Button type="button" variant="secondary" disabled={busy} onClick={() => void run(() => del("company/logo"))}>Remove</Button> : null}
            </div>
          ) : <p className="text-xs text-slate-500">Only an admin can change the logo.</p>}
        </div>
      </div>
      <div className="mt-3"><Feedback error={error} saved={saved} /></div>
    </Card>
  );
}

function Feedback({ error, saved }: { error: string | null; saved: boolean }) {
  if (error) return <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>;
  if (saved) return <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">Saved.</p>;
  return null;
}
