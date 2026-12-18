import { describe, expect, it } from "vitest";

import { visibleNav } from "@/lib/nav";

const labels = (perms: string[]) => visibleNav((p) => perms.includes(p)).flatMap((g) => g.items.map((i) => i.label));

describe("permission-gated navigation", () => {
  it("shows only Settings without permissions", () => {
    expect(labels([])).toEqual(["Settings"]);
  });
  it("hides finance and administration from a storekeeper-like user", () => {
    const l = labels(["dashboard:read", "materials:read", "suppliers:read"]);
    expect(l).toEqual(["Dashboard", "Raw materials", "Suppliers", "Settings"]);
  });
  it("drops groups that end up empty", () => {
    const groups = visibleNav((p) => p === "finance:read");
    expect(groups.map((g) => g.title)).toEqual(["Finance", "Account"]);
    expect(groups[0]!.items.map((i) => i.label)).toEqual(["Summary and debtors"]);
  });
});
