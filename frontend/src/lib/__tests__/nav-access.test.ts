import { describe, expect, it } from "vitest";

import { canOpen } from "@/lib/nav";

const staff = (...p: string[]) => (x: string) => p.includes(x);

describe("canOpen", () => {
  it("blocks a typed address the person could not reach by clicking", () => {
    expect(canOpen("/platform", staff("dashboard:read"))).toBe(false);
    expect(canOpen("/platform/money", staff("dashboard:read"))).toBe(false);
    expect(canOpen("/users/5", staff("sales:read"))).toBe(false);
    expect(canOpen("/security/alerts", staff("sales:read"))).toBe(false);
  });
  it("lets people into what their role includes, sub-pages included", () => {
    expect(canOpen("/invoices/12", staff("sales:read"))).toBe(true);
    expect(canOpen("/platform/money", staff("platform:manage"))).toBe(true);
  });
  it("leaves Settings and Account open to everyone signed in", () => {
    expect(canOpen("/settings", staff())).toBe(true);
    expect(canOpen("/account", staff())).toBe(true);
  });
});
