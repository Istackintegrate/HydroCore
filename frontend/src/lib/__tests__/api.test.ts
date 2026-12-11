import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, fieldErrors, get, post, setUnauthorizedHandler, toQuery } from "@/lib/api";

const json = (status: number, body: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => {
  vi.restoreAllMocks();
  setUnauthorizedHandler(null);
});

describe("toQuery", () => {
  it("drops empty values and encodes the rest", () => {
    expect(toQuery({ a: 1, b: "", c: null, d: undefined, e: "x y", f: false })).toBe("?a=1&e=x+y&f=false");
    expect(toQuery({})).toBe("");
  });
});

describe("api client", () => {
  it("calls the same-origin proxy with a JSON body", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, { ok: 1 }));
    await post("materials", { name: "Film" });
    const [url, init] = spy.mock.calls[0]!;
    expect(url).toBe("/bff/materials");
    expect((init as RequestInit).method).toBe("POST");
    expect((init as RequestInit).body).toBe('{"name":"Film"}');
  });

  it("turns the backend error shape into ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(409, { error: { code: "CONFLICT", message: "Duplicate SKU" } }));
    await expect(get("products")).rejects.toMatchObject({ status: 409, code: "CONFLICT", message: "Duplicate SKU" });
  });

  it("signals the app on 401 but not for a wrong MFA code", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(401, { error: { code: "UNAUTHENTICATED", message: "x" } }));
    await expect(get("auth/me")).rejects.toBeInstanceOf(ApiError);
    expect(handler).toHaveBeenCalledTimes(1);
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(json(401, { error: { code: "INVALID_MFA_CODE", message: "x" } }));
    await expect(post("auth/mfa/confirm", { code: "000000" })).rejects.toBeInstanceOf(ApiError);
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("reports network failure and returns undefined for 204", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("down"));
    await expect(get("x")).rejects.toMatchObject({ code: "NETWORK" });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(post("notifications/read-all")).resolves.toBeUndefined();
  });

  it("maps validation details to field messages", () => {
    const err = new ApiError(422, "VALIDATION_ERROR", "bad", [{ field: "quantity", issue: "must be positive" }]);
    expect(fieldErrors(err)).toEqual({ quantity: "must be positive" });
    expect(fieldErrors(new Error("x"))).toEqual({});
  });
});
