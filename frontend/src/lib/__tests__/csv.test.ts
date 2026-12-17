import { describe, expect, it } from "vitest";

import { toCsv } from "@/lib/csv";

describe("csv", () => {
  it("quotes commas, quotes and line breaks", () => {
    expect(toCsv([["a,b", 'say "hi"', "x\ny"]])).toBe('"a,b","say ""hi""","x\ny"');
  });
  it("neutralises spreadsheet formulas but leaves numbers alone", () => {
    expect(toCsv([["=SUM(A1)", "+1", "@x", -5, "Ada"]])).toBe("'=SUM(A1),'+1,'@x,-5,Ada");
  });
});
