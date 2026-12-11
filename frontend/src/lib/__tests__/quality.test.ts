import { describe, expect, it } from "vitest";

import { fromX100, toX100 } from "@/lib/quality";

describe("x100 helpers", () => {
  it("converts typed decimals without float error", () => {
    expect(toX100("7.2")).toBe(720);
    expect(toX100("7.05")).toBe(705);
    expect(toX100("0.29")).toBe(29);
    expect(toX100("5")).toBe(500);
  });
  it("rejects bad input", () => {
    for (const bad of ["", "x", "-1", "7.123", "7,2"]) expect(toX100(bad)).toBeNull();
  });
  it("formats stored values", () => {
    expect(fromX100(720)).toBe("7.20");
    expect(fromX100(null)).toBe("—");
  });
});
