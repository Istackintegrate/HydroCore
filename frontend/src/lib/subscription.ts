export interface Plan {
  code: string; name: string; monthly_kobo: number; yearly_kobo: number; max_users: number | null; perks: string; is_active: boolean;
}
export interface Subscription {
  state: "free" | "trial" | "active" | "grace" | "expired" | "restricted";
  locked: boolean; ends_at: string | null; days_left: number | null; plan_code: string | null;
  trial_ends_at: string | null; paid_until: string | null; grace_days: number;
  plans: Plan[]; bank: { bank_name: string | null; account_number: string | null; account_name: string | null };
  pending_payments: number; restricted_reason: string | null;
}
export interface SubPayment {
  id: number; company_id: number; company_name: string; plan_code: string; period: "monthly" | "yearly"; amount_kobo: number;
  reference: string; status: "pending" | "approved" | "rejected" | "cancelled"; review_note: string | null;
  requested_by: string; created_at: string; reviewed_at: string | null; paid_until_after: string | null;
}

export const STATE_LABEL: Record<string, string> = { free: "Not charged", trial: "Free trial", active: "Active", grace: "Payment due", expired: "Expired", restricted: "Restricted" };
export const STATE_TONE = { free: "slate", trial: "blue", active: "green", grace: "amber", expired: "red", restricted: "red" } as const;
export const PAY_TONE = { pending: "amber", approved: "green", rejected: "red", cancelled: "slate" } as const;

export function days(n: number | null | undefined): string {
  if (n === null || n === undefined) return "";
  return n === 1 ? "1 day" : `${n} days`;
}

/** The yearly price as "2 months free" style saving, worked out from the two prices. */
export function monthsFree(p: Plan): number {
  return Math.max(0, Math.round(12 - p.yearly_kobo / p.monthly_kobo));
}
