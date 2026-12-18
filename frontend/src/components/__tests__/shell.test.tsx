import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const logout = vi.fn().mockResolvedValue(undefined);
vi.mock("next/navigation", () => ({ usePathname: () => "/dashboard", useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/auth", () => ({
  useAuth: () => ({ user: { full_name: "Isah", role: "admin", mfa_enabled: true }, can: () => true, logout }),
}));
vi.mock("@/lib/hooks", () => ({ useGet: () => ({ data: { items: [], unread: 0 }, reload: vi.fn() }) }));
vi.mock("@/lib/api", () => ({ post: vi.fn() }));

import { Shell } from "../shell";

beforeEach(() => window.localStorage.clear());
afterEach(() => logout.mockClear());

describe("shell", () => {
  it("asks for confirmation before signing out, and Cancel keeps the session", async () => {
    render(<Shell>content</Shell>);
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("dialog", { name: "Sign out?" })).toBeInTheDocument();
    expect(logout).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(logout).not.toHaveBeenCalled();
  });

  it("signs out only after the user confirms", async () => {
    render(<Shell>content</Shell>);
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    fireEvent.click(await screen.findByRole("button", { name: "Yes, sign out" }));
    await waitFor(() => expect(logout).toHaveBeenCalledTimes(1));
  });

  it("collapses and expands the sidebar and remembers the choice", () => {
    const { unmount } = render(<Shell>content</Shell>);
    const toggle = screen.getByRole("button", { name: "Collapse sidebar" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toHaveAttribute("aria-expanded", "false");
    expect(window.localStorage.getItem("stokvia.sidebar.collapsed")).toBe("1");
    unmount();
    render(<Shell>content</Shell>);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Expand sidebar" }));
    expect(screen.getByRole("button", { name: "Collapse sidebar" })).toBeInTheDocument();
  });

  it("closes the phone menu when the person taps outside it, or presses Escape", () => {
    render(<Shell>content</Shell>);
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    expect(screen.getByTestId("menu-backdrop")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("menu-backdrop"));
    expect(screen.queryByTestId("menu-backdrop")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByTestId("menu-backdrop")).toBeNull();
  });
});
