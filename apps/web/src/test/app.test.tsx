import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ROUTES } from "@ops/contracts";
import { App } from "../App";
import { ToastProvider } from "../components/Toaster";
import { ThemeProvider } from "../lib/theme";

function renderApp(initialEntries: string[] = ["/"]) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={initialEntries}>
        <ThemeProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </ThemeProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function openPalette() {
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  return screen.findByRole("dialog");
}

describe("React shell", () => {
  it("renders the primary navigation and home heading", () => {
    renderApp();
    expect(screen.getByRole("heading", { name: "Home" })).toBeInTheDocument();
    for (const meta of Object.values(ROUTES)) {
      expect(screen.getByRole("link", { name: meta.label })).toHaveAttribute("href", meta.hash);
    }
  });

  it("renders current platform status copy on home", async () => {
    renderApp();
    expect(await screen.findByText("Platform status")).toBeInTheDocument();
    expect(screen.queryByText(/React scaffold/i)).not.toBeInTheDocument();
    expect(screen.queryByText("Scaffold status")).not.toBeInTheDocument();
    expect(
      screen.getByText("No silent spend; caps are enforced from server settings"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("ready")).toHaveLength(5);
  });

  it("shows the gateway version and signed-out state from the API", async () => {
    renderApp();
    expect(await screen.findByText("0.1.0-test")).toBeInTheDocument();
    expect((await screen.findAllByText("signed out")).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/onboarding",
    );
  });

  it("opens the command palette, searches, navigates, and updates breadcrumbs", async () => {
    renderApp();
    const dialog = await openPalette();
    const input = within(dialog).getByRole("combobox", { name: "Search commands" });
    await waitFor(() => expect(input).toHaveFocus());

    await userEvent.type(input, "onboarding");
    await userEvent.keyboard("{Enter}");

    expect(await screen.findByRole("heading", { name: "Onboarding" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(breadcrumb).getByText("Onboarding")).toHaveAttribute("aria-current", "page");
    expect(within(breadcrumb).getByRole("link", { name: "Ops Studio" })).toHaveAttribute(
      "href",
      "/",
    );
  });

  it("shows navigation commands first before the user types", async () => {
    renderApp();
    const dialog = await openPalette();
    expect(within(dialog).getByRole("option", { name: /Go to Home/ })).toBeInTheDocument();
    expect(within(dialog).getByRole("option", { name: /Go to SDLC Workflows/ })).toBeInTheDocument();
    expect(
      within(dialog).queryByRole("option", { name: /Theme: Daylight/ }),
    ).not.toBeInTheDocument();
  });

  it("runs appearance commands from the palette", async () => {
    renderApp();
    const dialog = await openPalette();
    const input = within(dialog).getByRole("combobox", { name: "Search commands" });
    await userEvent.type(input, "daylight");
    await userEvent.keyboard("{Enter}");
    expect(document.documentElement.dataset.theme).toBe("daylight");
  });

  it("closes the palette with Escape", async () => {
    renderApp();
    await openPalette();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("copies the current URL and raises a real notification", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    renderApp();
    const dialog = await openPalette();
    const input = within(dialog).getByRole("combobox", { name: "Search commands" });
    await userEvent.type(input, "copy current");
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByText("Current URL copied to the clipboard.")).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith(window.location.href);
    expect(
      screen.getByRole("button", { name: /Alerts 1 recent notifications/ }),
    ).toBeInTheDocument();
  });

  it("redirects protected routes to onboarding when signed out", async () => {
    renderApp(["/session"]);
    expect(await screen.findByRole("heading", { name: "Onboarding" })).toBeInTheDocument();
  });

  it("opens the mobile navigation as a modal and restores focus on Escape", async () => {
    renderApp();
    const menu = screen.getByRole("button", { name: "Menu" });
    fireEvent.click(menu);
    const dialog = await screen.findByRole("dialog", { name: "Navigation" });
    await waitFor(() =>
      expect(within(dialog).getByRole("button", { name: "Close navigation" })).toHaveFocus(),
    );
    await userEvent.keyboard("{Escape}");
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Navigation" })).not.toBeInTheDocument(),
    );
    expect(menu).toHaveFocus();
  });

  it("resizes the navigation rail with the keyboard and persists it", () => {
    renderApp();
    const divider = screen.getByRole("separator", { name: "Resize navigation rail" });
    expect(divider).toHaveAttribute("aria-valuenow", "248");
    fireEvent.keyDown(divider, { key: "ArrowRight" });
    expect(divider).toHaveAttribute("aria-valuenow", "256");
    expect(localStorage.getItem("ops.layout.rail")).toBe("256");
  });
});
