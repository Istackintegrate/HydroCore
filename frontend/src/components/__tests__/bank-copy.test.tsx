import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BankField } from "@/components/bank-field";
import { CopyButton } from "@/components/copy-button";
import { resolveLink } from "@/components/shell";

function Harness({ initial = "" }: { initial?: string }) {
  const [bank, setBank] = useState(initial);
  return (<><BankField value={bank} onChange={setBank} /><output data-testid="bank">{bank}</output></>);
}

describe("bank field", () => {
  it("lets people choose a listed bank", () => {
    render(<Harness />);
    fireEvent.change(screen.getByLabelText("Bank"), { target: { value: "Zenith Bank" } });
    expect(screen.getByTestId("bank").textContent).toBe("Zenith Bank");
    expect(screen.queryByLabelText("Bank name")).toBeNull();
  });
  it("lets people type a bank that is not listed", () => {
    render(<Harness />);
    fireEvent.change(screen.getByLabelText("Bank"), { target: { value: "__other__" } });
    fireEvent.change(screen.getByLabelText("Bank name"), { target: { value: "Katsina Community MFB" } });
    expect(screen.getByTestId("bank").textContent).toBe("Katsina Community MFB");
  });
  it("shows a saved bank that is not in the list as typed text", () => {
    render(<Harness initial="Katsina Community MFB" />);
    expect((screen.getByLabelText("Bank name") as HTMLInputElement).value).toBe("Katsina Community MFB");
  });
});

describe("copy button", () => {
  afterEach(() => vi.restoreAllMocks());
  it("says Copied after copying", async () => {
    Object.defineProperty(window, "isSecureContext", { value: true, configurable: true });
    Object.defineProperty(navigator, "clipboard", { value: { writeText: vi.fn().mockResolvedValue(undefined) }, configurable: true });
    render(<CopyButton text="1234567890" />);
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(screen.getByRole("button").textContent).toContain("Copied"));
  });
  it("falls back to the older copy method and says Copy failed if that fails too", async () => {
    Object.defineProperty(window, "isSecureContext", { value: false, configurable: true });
    document.execCommand = vi.fn().mockReturnValue(false);
    render(<CopyButton text="x" />);
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(screen.getByRole("button").textContent).toContain("Copy failed"));
  });
});

describe("notification links", () => {
  it("maps old links to real pages and ignores outside links", () => {
    expect(resolveLink("/production/batches/7")).toBe("/production/7");
    expect(resolveLink("/security/alerts/3")).toBe("/security/3");
    expect(resolveLink("/equipment/9")).toBe("/equipment");
    expect(resolveLink("/materials/4")).toBe("/materials/4");
    expect(resolveLink("https://evil.test")).toBeNull();
    expect(resolveLink("//evil.test")).toBeNull();
    expect(resolveLink(null)).toBeNull();
  });
});
