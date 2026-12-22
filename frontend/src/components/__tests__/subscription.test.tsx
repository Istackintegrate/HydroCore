import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Subscription } from "@/lib/subscription";

let sub: Partial<Subscription> | null = null;
let admin = true;
let path = "/dashboard";
const post = vi.fn();

vi.mock("next/navigation", () => ({ usePathname: () => path }));
vi.mock("next/link", () => ({ default: ({ href, children, ...r }: { href: string; children: React.ReactNode }) => <a href={href} {...r}>{children}</a> }));
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ can: (p: string) => (p === "subscription:manage" ? admin : true) }) }));
vi.mock("@/lib/hooks", () => ({
  useGet: (p: string) => (p === "subscription" ? { data: sub, error: null, loading: false, reload: vi.fn() } : { data: { items: [], page: 1, page_size: 10, total: 0 }, error: null, loading: false, reload: vi.fn() }),
}));
vi.mock("@/lib/api", async () => {
  class ApiError extends Error {}
  return { post: (...a: unknown[]) => post(...a), ApiError, fieldErrors: () => ({}) };
});

import { SubscriptionBanner } from "../subscription-banner";
import SubscriptionPage from "@/app/(app)/subscription/page";

const PLANS = [
  { code: "starter", name: "Starter", monthly_kobo: 1_000_000, yearly_kobo: 10_000_000, max_users: 3, perks: "Small team", is_active: true },
  { code: "pro", name: "Pro", monthly_kobo: 5_000_000, yearly_kobo: 50_000_000, max_users: null, perks: "Priority support", is_active: true },
];
const base: Subscription = { state: "trial", locked: false, ends_at: "2027-01-20T00:00:00Z", days_left: 20, plan_code: null, trial_ends_at: null, paid_until: null, grace_days: 7, plans: PLANS,
  bank: { bank_name: "GTBank", account_number: "0123456789", account_name: "Istack Ltd" }, pending_payments: 0, restricted_reason: null };

beforeEach(() => { sub = base; admin = true; path = "/dashboard"; post.mockReset().mockResolvedValue({}); });

describe("subscription banner", () => {
  it("stays hidden early in a trial", () => {
    const { container } = render(<SubscriptionBanner />);
    expect(container).toBeEmptyDOMElement();
  });
  it("warns in the last week of a trial and points an admin to the plans", () => {
    sub = { ...base, days_left: 5 };
    render(<SubscriptionBanner />);
    expect(screen.getByRole("status")).toHaveTextContent("ends in 5 days");
    expect(screen.getByRole("link", { name: "Choose a plan" })).toHaveAttribute("href", "/subscription");
  });
  it("tells staff without the right to pay to ask their administrator", () => {
    sub = { ...base, state: "grace", days_left: 3 }; admin = false;
    render(<SubscriptionBanner />);
    expect(screen.getByRole("status")).toHaveTextContent("3 days left");
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText(/Ask your administrator/)).toBeInTheDocument();
  });
  it("says the account is read-only once the plan has ended", () => {
    sub = { ...base, state: "expired", locked: true, days_left: 0 };
    render(<SubscriptionBanner />);
    expect(screen.getByRole("alert")).toHaveTextContent("read-only");
  });
  it("explains a restriction set by HydroCore, with the reason", () => {
    sub = { ...base, state: "restricted", locked: true, restricted_reason: "Subscription not paid" };
    render(<SubscriptionBanner />);
    expect(screen.getByRole("alert")).toHaveTextContent("Subscription not paid");
  });
  it("does not show on the subscription page itself", () => {
    sub = { ...base, state: "expired", days_left: 0 }; path = "/subscription";
    const { container } = render(<SubscriptionBanner />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("subscription page", () => {
  it("shows the trial and the plans, with the yearly saving", () => {
    render(<SubscriptionPage />);
    expect(screen.getByTestId("plan-title")).toHaveTextContent("Free trial");
    expect(screen.getByTestId("plan-days")).toHaveTextContent("20 days left");
    expect(screen.getByText("Unlimited staff accounts")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Yearly" }));
    expect(screen.getAllByText("2 months free").length).toBe(2);
  });
  it("sends the plan, period and reference after showing where to pay", async () => {
    render(<SubscriptionPage />);
    fireEvent.click(screen.getByRole("button", { name: "Choose Starter" }));
    expect(screen.getByText("0123456789")).toBeInTheDocument();
    const send = screen.getByRole("button", { name: "I have paid" });
    expect(send).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Transfer reference"), { target: { value: "GTB-778123" } });
    fireEvent.click(send);
    await waitFor(() => expect(post).toHaveBeenCalledWith("subscription/payments", { plan_code: "starter", period: "monthly", reference: "GTB-778123" }));
  });
  it("blocks choosing a plan until the payment account is set", () => {
    sub = { ...base, bank: { bank_name: null, account_number: null, account_name: null } };
    render(<SubscriptionPage />);
    expect(screen.getByRole("button", { name: "Choose Starter" })).toBeDisabled();
    expect(screen.getByText(/has not added its payment account/)).toBeInTheDocument();
  });
  it("shows no plans for a workspace that is never charged", () => {
    sub = { ...base, state: "free", days_left: null };
    render(<SubscriptionPage />);
    expect(screen.queryByRole("button", { name: /Choose/ })).toBeNull();
    expect(screen.getByText(/never charged/)).toBeInTheDocument();
  });
});
