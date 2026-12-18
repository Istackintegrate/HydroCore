"use client";

import Link from "next/link";
import QRCode from "qrcode";
import { use, useEffect, useState } from "react";

import { StatusBadge } from "@/components/status";
import { Button, ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { formatDate, formatKobo } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import { downloadInvoicePdf, type InvoiceDoc } from "@/lib/invoice-pdf";

interface Invoice { id: number; invoice_number: string; order_id: number; total_kobo: number; amount_paid_kobo: number; status: string; due_date: string; created_at: string }
interface Order {
  customer_name: string | null; subtotal_kobo: number; discount_kobo: number;
  lines: Array<{ id: number; product_name: string; quantity_bags: number; unit_price_kobo: number; line_total_kobo: number }>;
}
interface Company { bank_name?: string | null; account_number?: string | null; account_name?: string | null; name: string; logo: string | null; phone: string | null; address: string | null; city: string | null; state: string | null }

export default function InvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const inv = useGet<Invoice>(`invoices/${id}`);
  const order = useGet<Order>(inv.data ? `sales-orders/${inv.data.order_id}` : null);
  const company = useGet<Company>("company");
  const [qr, setQr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState(false);
  const url = typeof window === "undefined" ? "" : `${window.location.origin}/invoices/${id}`;

  useEffect(() => {
    let live = true;
    QRCode.toDataURL(`${window.location.origin}/invoices/${id}`, { margin: 1, width: 192 }).then((u) => live && setQr(u)).catch(() => live && setQr(null));
    return () => { live = false; };
  }, [id]);

  if (inv.error) return <ErrorNote error={inv.error} onRetry={inv.reload} />;
  if (!inv.data || (!order.data && !order.error) || (!company.data && !company.error)) return <Spinner />;
  const i = inv.data;
  const o = order.data;
  const c: Company = company.data ?? { name: "Your company", logo: null, phone: null, address: null, city: null, state: null };
  const billTo = o?.customer_name ?? "Walk-in customer";
  const subtotal = o?.subtotal_kobo ?? i.total_kobo;
  const discount = o?.discount_kobo ?? 0;

  async function download() {
    if (!o) return;
    setBusy(true);
    setFail(false);
    const doc: InvoiceDoc = {
      number: i.invoice_number, status: i.status, issued: formatDate(i.created_at), due: formatDate(i.due_date), billTo,
      lines: o.lines.map((l) => ({ name: l.product_name, bags: l.quantity_bags, price: l.unit_price_kobo, total: l.line_total_kobo })),
      subtotal, discount, total: i.total_kobo, paid: i.amount_paid_kobo, company: c, url,
    };
    try { await downloadInvoicePdf(doc); } catch { setFail(true); } finally { setBusy(false); }
  }

  return (
    <>
      <div className="print:hidden">
        <PageHeader
          title={i.invoice_number}
          subtitle="Everything on one page. Print it or save it as a PDF."
          actions={
            <>
              <Link href="/invoices" className="rounded-md px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">← All invoices</Link>
              <Button variant="secondary" onClick={() => window.print()}>Print</Button>
              <Button onClick={() => void download()} disabled={busy || !o}>{busy ? "Preparing…" : "Download PDF"}</Button>
            </>
          }
        />
        {fail ? <p role="alert" className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">Could not make the PDF. Try Print, then choose Save as PDF.</p> : null}
        {order.error ? <p role="status" className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">The product lines could not be loaded, so only the totals are shown.</p> : null}
      </div>

      <article aria-label={`Invoice ${i.invoice_number}`} className="mx-auto w-full max-w-3xl min-w-0 rounded-xl bg-white p-5 shadow-sm ring-1 ring-slate-200/80 sm:p-8 print:max-w-none print:rounded-none print:p-0 print:shadow-none print:ring-0">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-start gap-3">
            {c.logo ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={c.logo} alt="" className="h-14 w-14 shrink-0 rounded-md object-contain" />
            ) : null}
            <div className="min-w-0 text-sm text-slate-600">
              <p className="break-words font-display text-lg font-semibold text-slate-900">{c.name}</p>
              {c.address ? <p className="break-words">{c.address}</p> : null}
              {c.city || c.state ? <p>{[c.city, c.state].filter(Boolean).join(", ")}</p> : null}
              {c.phone ? <p>{c.phone}</p> : null}
            </div>
          </div>
          <div className="text-right">
            <p className="font-display text-2xl font-bold tracking-tight text-slate-900">Invoice</p>
            <p className="text-sm text-slate-700">{i.invoice_number}</p>
            <div className="mt-1"><StatusBadge status={i.status} /></div>
          </div>
        </header>

        <dl className="mt-6 grid gap-4 border-y border-slate-100 py-4 text-sm sm:grid-cols-3">
          <div><dt className="text-slate-500">Billed to</dt><dd className="mt-0.5 break-words font-medium text-slate-900">{billTo}</dd></div>
          <div><dt className="text-slate-500">Issued</dt><dd className="mt-0.5 font-medium text-slate-900">{formatDate(i.created_at)}</dd></div>
          <div><dt className="text-slate-500">Due</dt><dd className="mt-0.5 font-medium text-slate-900">{formatDate(i.due_date)}</dd></div>
        </dl>

        {o ? (
          <div className="mt-4 max-w-full overflow-x-auto">
            <table className="w-full min-w-[28rem] text-sm">
              <thead><tr className="bg-brand-50 text-left text-slate-700"><th className="px-3 py-2 font-medium">Product</th><th className="px-3 py-2 text-right font-medium">Bags</th><th className="px-3 py-2 text-right font-medium">Price</th><th className="px-3 py-2 text-right font-medium">Amount</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {o.lines.map((l) => (
                  <tr key={l.id}><td className="px-3 py-2">{l.product_name}</td><td className="px-3 py-2 text-right">{l.quantity_bags}</td><td className="px-3 py-2 text-right">{formatKobo(l.unit_price_kobo)}</td><td className="px-3 py-2 text-right">{formatKobo(l.line_total_kobo)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}

        <div className="mt-5 flex flex-wrap items-end justify-between gap-5">
          <div className="flex items-center gap-3">
            {qr ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={qr} alt={`QR code that opens invoice ${i.invoice_number}`} width={96} height={96} className="h-24 w-24" />
            ) : null}
            <p className="max-w-[10rem] text-xs text-slate-500">Scan to open this invoice online. Sign-in is needed.</p>
          </div>
          <dl className="ml-auto w-full max-w-xs space-y-1 text-sm">
            <div className="flex justify-between"><dt className="text-slate-600">Subtotal</dt><dd>{formatKobo(subtotal)}</dd></div>
            {discount ? <div className="flex justify-between"><dt className="text-slate-600">Discount</dt><dd>− {formatKobo(discount)}</dd></div> : null}
            <div className="flex justify-between border-t border-slate-200 pt-1 text-base font-semibold"><dt>Total</dt><dd>{formatKobo(i.total_kobo)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-600">Paid</dt><dd>{formatKobo(i.amount_paid_kobo)}</dd></div>
            <div className="flex justify-between font-semibold"><dt>Balance due</dt><dd>{formatKobo(i.total_kobo - i.amount_paid_kobo)}</dd></div>
          </dl>
        </div>
        {c.bank_name && c.account_number ? (
          <p className="mt-5 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700 print:bg-transparent print:px-0">
            <span className="font-medium">Pay to:</span> {c.bank_name}, {c.account_number}{c.account_name ? `, ${c.account_name}` : ""}
          </p>
        ) : null}
        <p className="mt-6 text-center text-xs text-slate-400">Issued with HydroCore</p>
      </article>
    </>
  );
}
