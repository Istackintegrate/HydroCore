import QRCode from "qrcode";

export interface InvoiceDoc {
  number: string;
  status: string;
  issued: string;
  due: string;
  billTo: string;
  lines: Array<{ name: string; bags: number; price: number; total: number }>;
  subtotal: number;
  discount: number;
  total: number;
  paid: number;
  company: { bank_name?: string | null; account_number?: string | null; account_name?: string | null; name: string; logo: string | null; phone: string | null; address: string | null; city: string | null; state: string | null };
  url: string;
}

// The built-in PDF font has no naira sign, so the PDF writes amounts as NGN.
const ngn = (kobo: number) => `NGN ${(kobo / 100).toLocaleString("en-NG", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** Builds the invoice as a PDF and downloads it. The library loads only when someone asks for the file. */
export async function downloadInvoicePdf(d: InvoiceDoc): Promise<void> {
  const { jsPDF } = await import("jspdf");
  const doc = new jsPDF({ unit: "pt", format: "a4" });
  const W = doc.internal.pageSize.getWidth();
  const M = 48;
  let y = M;

  if (d.company.logo) {
    const fmt = d.company.logo.startsWith("data:image/jpeg") ? "JPEG" : d.company.logo.startsWith("data:image/webp") ? "WEBP" : "PNG";
    try { doc.addImage(d.company.logo, fmt, M, y, 54, 54); } catch { /* a logo that cannot be drawn is skipped */ }
  }
  const tx = d.company.logo ? M + 66 : M;
  doc.setFont("helvetica", "bold").setFontSize(16).text(d.company.name, tx, y + 16);
  doc.setFont("helvetica", "normal").setFontSize(9).setTextColor(90);
  const place = [d.company.address, [d.company.city, d.company.state].filter(Boolean).join(", "), d.company.phone].filter(Boolean);
  place.forEach((l, i) => doc.text(String(l), tx, y + 31 + i * 12));
  doc.setTextColor(20).setFont("helvetica", "bold").setFontSize(20).text("INVOICE", W - M, y + 16, { align: "right" });
  doc.setFont("helvetica", "normal").setFontSize(10).text(d.number, W - M, y + 32, { align: "right" });
  doc.setFontSize(9).setTextColor(90).text(d.status.replace(/_/g, " ").toUpperCase(), W - M, y + 46, { align: "right" });

  y += 84;
  doc.setDrawColor(210).line(M, y, W - M, y);
  y += 22;
  doc.setTextColor(90).setFontSize(9).text("Billed to", M, y).text("Issued", W / 2, y).text("Due", W / 2 + 110, y);
  doc.setTextColor(20).setFontSize(11).text(d.billTo, M, y + 15).text(d.issued, W / 2, y + 15).text(d.due, W / 2 + 110, y + 15);

  y += 46;
  doc.setFillColor(238, 242, 255).rect(M, y, W - 2 * M, 22, "F");
  doc.setFont("helvetica", "bold").setFontSize(9).setTextColor(40);
  doc.text("Product", M + 8, y + 15).text("Bags", W - M - 230, y + 15, { align: "right" }).text("Price", W - M - 120, y + 15, { align: "right" }).text("Amount", W - M - 8, y + 15, { align: "right" });
  y += 22;
  doc.setFont("helvetica", "normal").setFontSize(10).setTextColor(20);
  for (const l of d.lines) {
    if (y > 700) { doc.addPage(); y = M; }
    y += 18;
    doc.text(doc.splitTextToSize(l.name, 250)[0] as string, M + 8, y).text(String(l.bags), W - M - 230, y, { align: "right" }).text(ngn(l.price), W - M - 120, y, { align: "right" }).text(ngn(l.total), W - M - 8, y, { align: "right" });
    doc.setDrawColor(235).line(M, y + 7, W - M, y + 7);
  }

  y += 30;
  const row = (label: string, val: string, bold = false) => {
    doc.setFont("helvetica", bold ? "bold" : "normal").setFontSize(bold ? 12 : 10).text(label, W - M - 190, y).text(val, W - M - 8, y, { align: "right" });
    y += bold ? 20 : 16;
  };
  row("Subtotal", ngn(d.subtotal));
  if (d.discount) row("Discount", `- ${ngn(d.discount)}`);
  row("Total", ngn(d.total), true);
  row("Paid", ngn(d.paid));
  row("Balance due", ngn(d.total - d.paid), true);

  if (d.company.bank_name && d.company.account_number) {
    y += 6;
    doc.setFont("helvetica", "bold").setFontSize(10).setTextColor(20).text("Pay to", M, y);
    doc.setFont("helvetica", "normal").text(`${d.company.bank_name}, ${d.company.account_number}${d.company.account_name ? `, ${d.company.account_name}` : ""}`, M + 44, y);
  }

  const qr = await QRCode.toDataURL(d.url, { margin: 1, width: 160 });
  const qy = Math.max(y + 10, 640);
  doc.addImage(qr, "PNG", M, qy, 80, 80);
  doc.setFont("helvetica", "normal").setFontSize(9).setTextColor(90).text("Scan to view this invoice online", M + 92, qy + 36).text(d.url, M + 92, qy + 50);
  doc.setFontSize(8).text(`Issued with HydroCore`, W - M, qy + 76, { align: "right" });
  doc.save(`${d.number}.pdf`);
}
