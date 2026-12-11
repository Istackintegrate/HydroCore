/** The API stores pH, turbidity and chlorine multiplied by 100 (integers). These convert from what people type and read. */
export function toX100(input: string): number | null {
  const t = input.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return null;
  const [w = "0", f = ""] = t.split(".");
  return Number(w) * 100 + Number(f.padEnd(2, "0"));
}

export function fromX100(n: number | null | undefined): string {
  return n === null || n === undefined ? "—" : (n / 100).toFixed(2);
}
