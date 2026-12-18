"use client";

import { useState } from "react";

import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Modal, PageHeader, Pager, Select, Spinner, Table } from "@/components/ui";
import { ApiError, post, type Page } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Application {
  id: number; company_name: string; rc_number: string; business_type: string; industry: string; address: string; city: string;
  state: string; phone: string; website: string | null; tin: string | null; description: string; logo?: string | null; contact_name: string;
  contact_role: string; email: string; referral: string | null; status: "pending" | "approved" | "rejected";
  review_note: string | null; reviewed_at: string | null; created_at: string;
}

const TYPE: Record<string, string> = { limited_company: "Limited company (RC)", business_name: "Business name (BN)", incorporated_trustees: "Incorporated trustees (IT)", other: "Other" };
const TONE = { pending: "amber", approved: "green", rejected: "red" } as const;
const q = (s: string) => encodeURIComponent(s);

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[9rem_1fr] gap-3 py-1.5 text-sm">
      <dt className="text-slate-500">{label}</dt>
      <dd className="break-words text-slate-900">{children}</dd>
    </div>
  );
}

export default function ApplicationsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("pending");
  const [open, setOpen] = useState<Application | null>(null);
  const [mode, setMode] = useState<"view" | "approve" | "reject">("view");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const list = useGet<Page<Application>>("platform/applications", { page, page_size: 20, search, status });

  function close() { setOpen(null); setMode("view"); setReason(""); setActionError(null); }

  async function decide() {
    if (!open) return;
    setBusy(true);
    setActionError(null);
    try {
      if (mode === "approve") await post(`platform/applications/${open.id}/approve`);
      else await post(`platform/applications/${open.id}/reject`, { reason: reason.trim() });
      close();
      list.reload();
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Could not save the decision.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Applications" subtitle="Companies asking to join. Check each one is real before you approve it." />
      <Card>
        <div className="mb-3 grid gap-3 sm:grid-cols-[1fr_12rem]">
          <Field label="Search by company, email or RC number">{(id) => <Input id={id} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />}</Field>
          <Field label="Status">{(id) => (
            <Select id={id} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              <option value="pending">Waiting</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="">All</option>
            </Select>
          )}</Field>
        </div>
        {list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <Spinner /> : !list.data?.items.length ? <Empty>No applications here.</Empty> : (
          <>
            <Table rows={list.data.items} rowKey={(a) => a.id} onRowClick={setOpen} columns={[
              { header: "Company", cell: (a) => (
                <span className="flex items-center gap-2">
                  {a.logo ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={a.logo} alt="" className="h-8 w-8 shrink-0 rounded object-contain ring-1 ring-slate-200" />
                  ) : null}
                  <span className="font-medium text-slate-900">{a.company_name}<span className="block text-xs font-normal text-slate-500">{a.rc_number}</span></span>
                </span>
              ) },
              { header: "Applicant", cell: (a) => <span>{a.contact_name}<span className="block text-xs text-slate-500">{a.email}</span></span> },
              { header: "Location", cell: (a) => `${a.city}, ${a.state}` },
              { header: "Applied", cell: (a) => formatDateTime(a.created_at) },
              { header: "Status", cell: (a) => <Badge tone={TONE[a.status]}>{a.status === "pending" ? "Waiting" : a.status === "approved" ? "Approved" : "Rejected"}</Badge> },
            ]} />
            <Pager page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Card>

      {open ? (
        <Modal title={mode === "approve" ? `Approve ${open.company_name}?` : mode === "reject" ? `Reject ${open.company_name}?` : open.company_name} onClose={close}>
          {mode === "view" ? (
            <>
              {open.logo ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={open.logo} alt={`${open.company_name} logo`} className="mb-3 h-16 w-16 rounded-lg object-contain ring-1 ring-slate-200" />
              ) : null}
              <dl className="divide-y divide-slate-100">
                <Row label="Registration">{TYPE[open.business_type] ?? open.business_type}, {open.rc_number}</Row>
                <Row label="Industry">{open.industry}</Row>
                <Row label="Address">{open.address}, {open.city}, {open.state}</Row>
                <Row label="Phone">{open.phone}</Row>
                <Row label="Website">{open.website ? <a href={open.website} target="_blank" rel="noopener noreferrer" className="text-brand-700 hover:underline">{open.website}</a> : "None given"}</Row>
                <Row label="Tax ID">{open.tin ?? "None given"}</Row>
                <Row label="What they do">{open.description}</Row>
                <Row label="Applicant">{open.contact_name}, {open.contact_role}</Row>
                <Row label="Email">{open.email}</Row>
                <Row label="Heard about us">{open.referral ?? "Not said"}</Row>
                <Row label="Applied">{formatDateTime(open.created_at)}</Row>
                {open.status !== "pending" ? <Row label="Decision">{open.status === "approved" ? "Approved" : `Rejected: ${open.review_note ?? ""}`}{open.reviewed_at ? ` (${formatDateTime(open.reviewed_at)})` : ""}</Row> : null}
              </dl>
              <div className="mt-4 rounded-lg bg-slate-50 p-3 text-sm">
                <p className="mb-1 font-medium text-slate-900">Check it yourself</p>
                <ul className="space-y-1 text-brand-700">
                  <li><a className="hover:underline" target="_blank" rel="noopener noreferrer" href="https://search.cac.gov.ng/home">Look up the registration on the CAC public search</a> (search for {open.rc_number})</li>
                  <li><a className="hover:underline" target="_blank" rel="noopener noreferrer" href={`https://www.google.com/search?q=${q(`"${open.company_name}" ${open.rc_number}`)}`}>Search the web for the company and number</a></li>
                  <li><a className="hover:underline" target="_blank" rel="noopener noreferrer" href={`https://www.google.com/maps/search/${q(`${open.address} ${open.city}`)}`}>See the address on a map</a></li>
                  <li><a className="hover:underline" target="_blank" rel="noopener noreferrer" href={`https://www.google.com/search?q=${q(`"${open.contact_name}" "${open.company_name}"`)}`}>Search for the applicant with the company</a></li>
                </ul>
                <p className="mt-2 text-xs text-slate-500">Confirm the registered name and number match, the company is active, and the applicant is connected to it. Call the phone number if you are unsure.</p>
              </div>
              {open.status === "pending" ? (
                <div className="mt-5 flex justify-end gap-2">
                  <Button variant="danger" onClick={() => setMode("reject")}>Reject</Button>
                  <Button onClick={() => setMode("approve")}>Approve</Button>
                </div>
              ) : null}
            </>
          ) : mode === "approve" ? (
            <>
              <p className="text-sm text-slate-600">This creates a private workspace for {open.company_name} and lets {open.contact_name} sign in as its administrator with the password they chose.</p>
              {actionError ? <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{actionError}</p> : null}
              <div className="mt-5 flex justify-end gap-2">
                <Button variant="secondary" onClick={() => setMode("view")} autoFocus>Back</Button>
                <Button onClick={decide} disabled={busy}>{busy ? "Creating workspace…" : "Approve and create"}</Button>
              </div>
            </>
          ) : (
            <>
              <p className="mb-3 text-sm text-slate-600">Say why. This is kept in the record. The applicant is told only that the application was not approved.</p>
              <Field label="Reason">{(id) => <Input id={id} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
              {actionError ? <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{actionError}</p> : null}
              <div className="mt-5 flex justify-end gap-2">
                <Button variant="secondary" onClick={() => setMode("view")} autoFocus>Back</Button>
                <Button variant="danger" onClick={decide} disabled={busy || reason.trim().length < 5}>{busy ? "Saving…" : "Reject application"}</Button>
              </div>
            </>
          )}
        </Modal>
      ) : null}
    </>
  );
}
