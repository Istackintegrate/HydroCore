import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

import RegisterPage from "../page";

describe("register page", () => {
  beforeEach(() => { replace.mockReset(); vi.restoreAllMocks(); });

  function fill(password = "Strong-pass-123") {
    fireEvent.change(screen.getByLabelText("Company name"), { target: { value: "Acme Foods" } });
    fireEvent.change(screen.getByLabelText("Your full name"), { target: { value: "Ada Okafor" } });
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "ada@acme.test" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: password } });
  }

  it("keeps the button off until the password is strong enough", () => {
    render(<RegisterPage />);
    fill("short1");
    expect(screen.getByRole("button", { name: "Create company" })).toBeDisabled();
    fill();
    expect(screen.getByRole("button", { name: "Create company" })).toBeEnabled();
  });

  it("registers, signs in and opens the dashboard", async () => {
    const f = vi.fn().mockResolvedValue(new Response("{}", { status: 201 }));
    vi.stubGlobal("fetch", f);
    render(<RegisterPage />);
    fill();
    fireEvent.click(screen.getByRole("button", { name: "Create company" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/dashboard"));
    expect(f.mock.calls[0]?.[0]).toBe("/bff/companies/register");
    expect(f.mock.calls[1]?.[0]).toBe("/bff/auth/login");
  });

  it("shows the server's message when the email is taken", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "EMAIL_TAKEN", message: "An account with this email already exists." } }), { status: 409 })));
    render(<RegisterPage />);
    fill();
    fireEvent.click(screen.getByRole("button", { name: "Create company" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already exists");
    expect(replace).not.toHaveBeenCalled();
  });

  it("lets people see the password they typed", () => {
    render(<RegisterPage />);
    fill();
    const input = screen.getByLabelText("Password") as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(input.type).toBe("text");
  });
});
