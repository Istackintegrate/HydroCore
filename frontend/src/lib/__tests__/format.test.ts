import { describe, expect, it } from "vitest";

import { formatDate, formatKobo, formatNumber, nairaToKobo, titleCase } from "@/lib/format";

describe("money", () => {
  it("formats kobo as naira", () => {
    expect(formatKobo(125050)).toContain("1,250.50");
    expect(formatKobo(0)).toContain("0.00");
    expect(formatKobo(null)).toBe("—");
  });
  it("parses typed naira into integer kobo without float error", () => {
    expect(nairaToKobo("1,250.50")).toBe(125050);
    expect(nairaToKobo("₦ 0.1")).toBe(10);
    expect(nairaToKobo("19.99")).toBe(1999);
    expect(nairaToKobo("12")).toBe(1200);
  });
  it("rejects malformed amounts", () => {
    for (const bad of ["", "abc", "-5", "1.234", "1e3", "1..2"]) expect(nairaToKobo(bad)).toBeNull();
  });
});

describe("dates and labels", () => {
  it("does not shift business dates across timezones", () => {
    expect(formatDate("2026-03-01")).toMatch(/1/);
    expect(formatDate("2026-03-01")).toContain("Mar");
    expect(formatDate(null)).toBe("—");
  });
  it("formats numbers and titles", () => {
    expect(formatNumber(1234567)).toBe("1,234,567");
    expect(titleCase("production_supervisor")).toBe("Production Supervisor");
  });
});
