import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { Modal } from "@/components/Modal";
import { Button } from "@/components/ui/button";
import { LanguageProvider } from "@/i18n/LanguageProvider";
import { asGuest, asUser, json, mockApi, renderApp } from "@/test/utils";

describe("Button", () => {
  it("meets the 44px touch-target rule via min-h-11", () => {
    render(<Button>ok</Button>);
    expect(screen.getByRole("button", { name: "ok" })).toHaveClass("min-h-11");
  });
});

describe("Modal", () => {
  function Demo() {
    const [open, setOpen] = useState(false);
    return (
      <LanguageProvider>
        <button
          onClick={() => {
            setOpen(true);
          }}
        >
          open
        </button>
        <Modal open={open} onOpenChange={setOpen} title="Offer" description="Make an offer">
          <input aria-label="amount" />
        </Modal>
      </LanguageProvider>
    );
  }

  it("is labelled, traps focus, closes on Escape and gives focus back", async () => {
    render(<Demo />);
    await userEvent.click(screen.getByRole("button", { name: "open" }));
    const dialog = screen.getByRole("dialog", { name: "Offer" });
    expect(dialog).toHaveAccessibleDescription("Make an offer");
    for (let i = 0; i < 4; i++) {
      await userEvent.tab();
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "open" })).toHaveFocus();
    });
  });
});

describe("layout", () => {
  it("shows the demo notice and five bottom tabs", async () => {
    mockApi(asGuest);
    renderApp("/");
    await screen.findByRole("link", { name: "Gal" });
    expect(screen.getByText("Tijaabo (Demo) — lacag dhab ah lama bixiyo")).toBeInTheDocument();
    const bottom = screen.getAllByRole("navigation", { name: "Menu-ga guud" }).at(-1);
    if (!bottom) throw new Error("no bottom navigation");
    expect(within(bottom).getAllByRole("link").map((a) => a.textContent)).toEqual([
      "Raadi",
      "Iibi",
      "Dalabyo",
      "Gaadiid",
      "Boggayga",
    ]);
  });

  it("offers Admin to admins only", async () => {
    mockApi(asUser());
    renderApp("/");
    await screen.findByRole("button", { name: "Menu-ga akoonka" });
    expect(screen.queryByRole("link", { name: "Maamul" })).not.toBeInTheDocument();
  });

  it("shows Admin to an admin", async () => {
    mockApi(asUser({ role: "admin" }));
    renderApp("/");
    expect(await screen.findByRole("link", { name: "Maamul" })).toHaveAttribute("href", "/admin");
  });

  it("switches the theme", async () => {
    mockApi(asGuest);
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "U beddel muuqaalka madow" }));
    expect(document.documentElement).toHaveClass("dark");
    await userEvent.click(screen.getByRole("button", { name: "U beddel muuqaalka iftiinka" }));
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("shows a 404 page for unknown addresses", async () => {
    mockApi(asGuest);
    renderApp("/no-such-page");
    await screen.findByRole("heading", { name: "Bogga lama helin" });
  });
});

describe("NotificationBell", () => {
  it("counts unread items, translates them, and marks one read when opened", async () => {
    const calls = mockApi({
      ...asUser(),
      "GET /api/v1/me/notifications": () =>
        json(200, {
          unread_count: 1,
          items: [
            {
              id: "6f1c2a4e-0b7d-4c55-9a1e-58a3c2d9e001",
              type: "order_paid",
              params: { order_number: "XM-1" },
              link: "/orders?id=9",
              read_at: null,
              created_at: "2026-12-20T10:00:00Z",
            },
          ],
        }),
      "POST /api/v1/me/notifications/read": () => json(200, { updated: 1 }),
    });
    const { router } = renderApp("/");
    await userEvent.click(
      await screen.findByRole("button", { name: "Ogeysiisyo, 1 aan la akhrin" }),
    );
    await userEvent.click(
      await screen.findByRole("menuitem", { name: /Dalabka XM-1 waa la bixiyay \(Demo\)/ }),
    );
    await waitFor(() => {
      expect(router.state.location.pathname + router.state.location.search).toBe("/orders?id=9");
    });
    expect(calls.find((c) => c.path.endsWith("/read"))?.body).toEqual({
      ids: ["6f1c2a4e-0b7d-4c55-9a1e-58a3c2d9e001"],
      all: false,
    });
  });
});
