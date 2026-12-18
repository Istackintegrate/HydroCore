import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { EntryTable, KIND_LABEL, MoneyField, type WalletEntry } from "@/components/wallet-parts";
import { visibleNav } from "@/lib/nav";

const entry = (over: Partial<WalletEntry>): WalletEntry => ({
  id: 1, kind: "transfer_in", amount_kobo: 40000, balance_after_kobo: 40000, description: null,
  counterparty_name: "Acme Foods", request_id: null, created_by: "a@x.test", created_at: "2026-12-17T10:00:00Z", ...over,
});

describe("wallet ledger", () => {
  it("shows money in with a plus sign, money out with a minus sign, and who it came from or went to", () => {
    render(<EntryTable rows={[entry({}), entry({ id: 2, kind: "transfer_out", amount_kobo: -15000, balance_after_kobo: 25000, counterparty_name: "Bravo Water" })]} />);
    expect(screen.getByText(/\+.*400\.00/)).toBeTruthy();
    expect(screen.getByText(/−.*150\.00/)).toBeTruthy();
    expect(screen.getByText("From Acme Foods")).toBeTruthy();
    expect(screen.getByText("To Bravo Water")).toBeTruthy();
  });
  it("has a plain label for every kind of entry", () => {
    for (const k of ["deposit", "withdrawal", "transfer_in", "transfer_out", "adjustment_credit", "adjustment_debit"]) expect(KIND_LABEL[k]).toBeTruthy();
  });
  it("keeps only digits, commas and dots in an amount box", () => {
    let value = "";
    render(<MoneyField label="Amount" value="" onChange={(v) => { value = v; }} />);
    const box = screen.getByLabelText("Amount") as HTMLInputElement;
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    set.call(box, "₦12a,5.0-0");
    box.dispatchEvent(new Event("input", { bubbles: true }));
    expect(value).toBe("12,5.00");
  });
});

describe("wallet navigation", () => {
  it("shows Wallet to people who can view it, and the money queue only to the owner", () => {
    const staff = visibleNav((p) => p === "wallet:view").flatMap((g) => g.items.map((i) => i.href));
    expect(staff).toContain("/wallet");
    expect(staff).not.toContain("/platform/money");
    const owner = visibleNav((p) => p === "platform:manage").flatMap((g) => g.items.map((i) => i.href));
    expect(owner).toContain("/platform/money");
    expect(owner).not.toContain("/wallet");
    expect(visibleNav(() => false).flatMap((g) => g.items.map((i) => i.href))).toEqual(["/settings"]);
  });
});
