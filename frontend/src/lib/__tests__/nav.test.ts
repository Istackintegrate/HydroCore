import { describe, expect, it } from "vitest";

import { visibleNav } from "@/lib/nav";

const labels = (perms: string[]) => visibleNav((p) => perms.includes(p)).flatMap((g) => g.items.map((i) => i.label));

describe("permission-gated navigation", () => {
  it("shows nothing without permissions", () => {
    expect(labels([])).toEqual([]);
  });
  it("hides finance and administration from a storekeeper-like user", () => {
    const l = labels(["dashboard:read", "materials:read", "suppliers:read"]);
    expect(l).toEqual(["Dashboard", "Raw materials", "Suppliers"]);
  });
  it("drops groups that end up empty", () => {
    const groups = visibleNav((p) => p === "finance:read");
    expect(groups.map((g) => g.title)).toEqual(["Finance"]);
    expect(groups[0]!.items.map((i) => i.label)).toEqual(["Summary and debtors"]);
  });
});
