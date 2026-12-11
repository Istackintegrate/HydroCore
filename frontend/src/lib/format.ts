const NAIRA = new Intl.NumberFormat("en-NG", { style: "currency", currency: "NGN", minimumFractionDigits: 2 });
const NUMBER = new Intl.NumberFormat("en-NG");

/** Money is integer kobo everywhere in the API. */
export function formatKobo(kobo: number | null | undefined): string {
  if (kobo === null || kobo === undefined) return "—";
  return NAIRA.format(kobo / 100);
}

/** Parse a naira amount typed by a person ("1,250.50") into integer kobo, or null when invalid. */
export function nairaToKobo(input: string): number | null {
  const cleaned = input.replace(/[₦,\s]/g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return null;
  const [whole = "0", frac = ""] = cleaned.split(".");
  return Number(whole) * 100 + Number(frac.padEnd(2, "0"));
}

export function formatNumber(n: number | null | undefined): string {
  return n === null || n === undefined ? "—" : NUMBER.format(n);
}

const DATE_TIME = new Intl.DateTimeFormat("en-NG", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Africa/Lagos",
});
const DATE_ONLY = new Intl.DateTimeFormat("en-NG", { dateStyle: "medium", timeZone: "UTC" });

/** UTC ISO timestamp -> Lagos date and time. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : DATE_TIME.format(d);
}

/** Business date (YYYY-MM-DD, already local) -> readable date without timezone shifting. */
export function formatDate(date: string | null | undefined): string {
  if (!date) return "—";
  const d = new Date(`${date.slice(0, 10)}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? "—" : DATE_ONLY.format(d);
}

export function titleCase(s: string): string {
  return s.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID().replace(/-/g, "");
}
