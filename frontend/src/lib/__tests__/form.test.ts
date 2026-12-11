import { describe, expect, it } from "vitest";

import { buildPayload, type FieldDef } from "@/components/form";

const fields: FieldDef[] = [
  { name: "name", label: "Name", type: "text", required: true },
  { name: "qty", label: "Qty", type: "number", required: true, min: 1, max: 100 },
  { name: "price", label: "Price", type: "kobo" },
  { name: "note", label: "Note", type: "textarea" },
];

describe("buildPayload", () => {
  it("converts numbers and naira to integers and omits empty optionals", () => {
    const r = buildPayload(fields, { name: " Film ", qty: "5", price: "1,250.50", note: "" });
    expect(r.payload).toEqual({ name: "Film", qty: 5, price: 125050 });
  });
  it("reports required, range and format errors", () => {
    const r = buildPayload(fields, { name: "", qty: "0", price: "abc", note: "" });
    expect(r.errors).toMatchObject({ name: "Required", qty: "Must be at least 1", price: expect.any(String) });
    expect(buildPayload(fields, { name: "a", qty: "1.5", price: "", note: "" }).errors?.qty).toBe("Enter a whole number");
    expect(buildPayload(fields, { name: "a", qty: "101", price: "", note: "" }).errors?.qty).toBe("Must be at most 100");
  });
});

describe("numeric selects", () => {
  it("sends ids as numbers", () => {
    const f: FieldDef[] = [{ name: "product_id", label: "Product", type: "select", required: true, asNumber: true }];
    expect(buildPayload(f, { product_id: "7" }).payload).toEqual({ product_id: 7 });
    expect(buildPayload(f, { product_id: "x" }).errors?.product_id).toBe("Invalid choice");
  });
});
