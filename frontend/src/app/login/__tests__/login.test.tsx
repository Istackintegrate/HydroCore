import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

import LoginPage from "../page";

const res = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { vi.restoreAllMocks(); replace.mockClear(); });

function fill(email: string, password: string) {
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: email } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: password } });
}

describe("login", () => {
  it("asks for the authenticator code when the server requires it, then signs in", async () => {
    const spy = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(res(401, { error: { code: "MFA_REQUIRED", message: "Enter the code" } }))
      .mockResolvedValueOnce(res(200, { ok: true }));
    render(<LoginPage />);
    fill("a@b.co", "Secret-pass-123");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    const code = await screen.findByLabelText(/Authenticator code/);
    fireEvent.change(code, { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: /Verify and sign in/ }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/dashboard"));
    expect(JSON.parse(spy.mock.calls[1]![1]!.body as string)).toEqual({ email: "a@b.co", password: "Secret-pass-123", otp: "123456" });
  });

  it("shows the server's message on bad credentials and does not navigate", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(res(401, { error: { code: "INVALID_CREDENTIALS", message: "Email or password is incorrect" } }));
    render(<LoginPage />);
    fill("a@b.co", "wrong-password-1");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect");
    expect(replace).not.toHaveBeenCalled();
  });

  it("lets the user reveal and hide the password they typed", () => {
    render(<LoginPage />);
    fill("a@b.co", "My-typed-pass-1");
    const input = screen.getByLabelText("Password") as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(input.type).toBe("text");
    expect(input.value).toBe("My-typed-pass-1");
    fireEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(input.type).toBe("password");
  });
});
