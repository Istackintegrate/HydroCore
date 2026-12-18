import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import RegisterPage from "../page";

const LABELS: Record<string, string> = {
  "Registered company name": "Acme Foods Ltd",
  "CAC registration number": "RC 1234567",
  Industry: "Food and beverage",
  "Office address": "12 Market Road",
  "City or town": "Katsina",
  State: "Katsina",
  "Company phone": "+2348012345678",
  "What does your company do, and what will you use HydroCore for?": "We bottle and sell table water across the state.",
  "Your full name": "Ada Okafor",
  "Your role in the company": "Managing director",
  "Work email": "ada@acme.test",
  "Choose a password": "Strong-pass-123",
};

function fill(overrides: Record<string, string> = {}) {
  for (const [label, value] of Object.entries({ ...LABELS, ...overrides })) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
}
const send = () => screen.getByRole("button", { name: "Send application" });

describe("application page", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("stays disabled until the details and the confirmation are complete", () => {
    render(<RegisterPage />);
    fill();
    expect(send()).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/I confirm that these details are true/));
    expect(send()).toBeEnabled();
    fill({ "Choose a password": "short1" });
    expect(send()).toBeDisabled();
    fill({ "Registered company name": "A" });
    expect(send()).toBeDisabled();
  });

  it("sends every detail to the apply route and thanks the applicant", async () => {
    const f = vi.fn().mockResolvedValue(new Response("{}", { status: 201 }));
    vi.stubGlobal("fetch", f);
    render(<RegisterPage />);
    fill();
    fireEvent.click(screen.getByLabelText(/I confirm that these details are true/));
    fireEvent.click(send());
    expect(await screen.findByText("Application received")).toBeInTheDocument();
    expect(f.mock.calls[0]?.[0]).toBe("/bff/companies/apply");
    const body = JSON.parse(f.mock.calls[0]?.[1].body);
    expect(body).toMatchObject({ company_name: "Acme Foods Ltd", rc_number: "RC 1234567", state: "Katsina", confirm_accurate: true });
    expect(body.website).toBeUndefined();
  });

  it("shows the server's message when the email is taken", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "EMAIL_TAKEN", message: "An account with this email already exists." } }), { status: 409 })));
    render(<RegisterPage />);
    fill();
    fireEvent.click(screen.getByLabelText(/I confirm that these details are true/));
    fireEvent.click(send());
    expect(await screen.findByRole("alert")).toHaveTextContent("already exists");
    expect(screen.queryByText("Application received")).toBeNull();
  });

  it("lets people see the password they typed", async () => {
    render(<RegisterPage />);
    fill();
    const input = screen.getByLabelText("Choose a password") as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    await waitFor(() => expect(input.type).toBe("text"));
  });
});
