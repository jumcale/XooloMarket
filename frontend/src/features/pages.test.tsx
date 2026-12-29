import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ACTION_TEXT } from "@/test/actionText";
import { BROWSE, card, emptyHome, listing, offer, order, page } from "@/test/fixtures";
import { apiError, asGuest, asUser, json, mockApi, renderApp } from "@/test/utils";

const DETAIL = `GET /api/v1/listings/${card.id}`;
const button = (name: string | RegExp) => screen.findByRole("button", { name });
const noButton = (name: string) => {
  expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
};

beforeEach(() => {
  localStorage.setItem("xm-lang", "en");
});

describe("home", () => {
  it("keeps filters in the URL and offers a way out of an empty result", async () => {
    const filtered =
      "GET /api/v1/listings?species=camel&region=togdheer&district=burao&max_price=500&currency=USD&sort=newest&page=1&limit=20";
    mockApi({
      ...asGuest,
      ...emptyHome,
      [BROWSE]: () => page([card]),
      "GET /api/v1/listings?species=camel&sort=newest&page=1&limit=20": () => page([card]),
      [filtered]: () => page([]),
    });
    const { router } = renderApp("/");
    await screen.findByRole("heading", { name: card.title });
    await userEvent.click(await button("Camels"));
    await userEvent.click(await button("Filters"));
    await userEvent.selectOptions(await screen.findByLabelText("Region"), "togdheer");
    await userEvent.selectOptions(screen.getByLabelText("District"), "burao");
    await userEvent.type(screen.getByLabelText("Highest price per animal"), "500");
    await userEvent.click(await button("Show results"));

    await screen.findByRole("heading", { name: "No matching listings" });
    expect(router.state.location.search).toBe(
      "?species=camel&region=togdheer&district=burao&currency=USD&max_price=500",
    );
    await userEvent.click(await button("Clear filters"));
    await screen.findByRole("heading", { name: card.title });
    expect(router.state.location.search).toBe("");
  });

  it("saves a favorite at once and takes it back if the server refuses", async () => {
    let answer: (response: Response) => void = () => undefined;
    mockApi({
      ...asUser(),
      ...emptyHome,
      [BROWSE]: () => page([card]),
      [`PUT /api/v1/listings/${card.id}/favorite`]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve;
        }),
    });
    renderApp("/");
    await button("Account menu");
    const heart = await button(`Save: ${card.title}`);
    await userEvent.click(heart);
    await waitFor(() => {
      expect(heart).toHaveAttribute("aria-pressed", "true");
    });
    answer(apiError(404, "listing_not_found"));
    await waitFor(() => {
      expect(heart).toHaveAttribute("aria-pressed", "false");
    });
    expect(await screen.findByText("This listing isn't available.")).toBeInTheDocument();
  });

  it("explains a failed request and can retry", async () => {
    let fail = true;
    mockApi({
      ...asGuest,
      ...emptyHome,
      [BROWSE]: () => (fail ? apiError(503, "db_unavailable") : page([card])),
    });
    renderApp("/");
    const retry = await button("Try again");
    fail = false;
    await userEvent.click(retry);
    await screen.findByRole("heading", { name: card.title });
  });
});

describe("listing", () => {
  const view = { [`POST /api/v1/listings/${card.id}/view`]: () => json(200, { counted: true }) };

  it("sends a guest who wants to make an offer to login and back", async () => {
    mockApi({ ...asGuest, ...view, [DETAIL]: () => json(200, listing()) });
    const { router } = renderApp(`/listing/${card.id}`);
    await userEvent.click(await button("Make an offer"));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/login");
    });
    expect(router.state.location.search).toContain(encodeURIComponent(card.id));
  });

  it("gives the owner Edit, and doesn't count their visit", async () => {
    const calls = mockApi({
      ...asUser(),
      [DETAIL]: () => json(200, listing({ is_owner: true })),
      "GET /api/v1/me/favorites": () => json(200, []),
    });
    renderApp(`/listing/${card.id}`);
    expect(await screen.findByRole("link", { name: "Edit listing" })).toHaveAttribute(
      "href",
      `/sell/${card.id}/edit`,
    );
    noButton("Make an offer");
    noButton("Contact seller");
    expect(calls.some((c) => c.path.endsWith("/view"))).toBe(false);
  });

  it("is honest about checks and health, and opens videos safely", async () => {
    mockApi({ ...asGuest, ...view, [DETAIL]: () => json(200, listing()) });
    renderApp(`/listing/${card.id}`);
    expect(await screen.findByText(/not a government or veterinary certification/)).toBeVisible();
    expect(screen.getByText("Health (as the seller reports it)")).toBeVisible();
    const video = screen.getByRole("link", { name: "Watch the video" });
    expect(video).toHaveAttribute("rel", expect.stringContaining("noopener noreferrer"));
    expect(document.querySelector("iframe")).toBeNull();
  });

  it("explains how the contact unlocks", async () => {
    mockApi({
      ...asUser(),
      ...view,
      [DETAIL]: () => json(200, listing()),
      "GET /api/v1/me/favorites": () => json(200, []),
      [`GET /api/v1/listings/${card.id}/contact`]: () => apiError(403, "contact_locked"),
    });
    renderApp(`/listing/${card.id}`);
    await button("Account menu");
    await userEvent.click(await button("Contact seller"));
    expect(await screen.findByText(/unlock once you have a confirmed, paid/)).toBeVisible();
  });

  it("suggests the exact total and sends the offer as entered", async () => {
    const calls = mockApi({
      ...asUser(),
      ...view,
      [DETAIL]: () => json(200, listing()),
      "GET /api/v1/me/favorites": () => json(200, []),
      "GET /api/v1/me/offers?role=buyer": () => json(200, []),
      [`POST /api/v1/listings/${card.id}/offers`]: () => json(201, offer()),
    });
    const { router } = renderApp(`/listing/${card.id}`);
    await button("Account menu");
    await userEvent.click(await button("Make an offer"));
    const quantity = await screen.findByLabelText("How many animals");
    await userEvent.clear(quantity);
    await userEvent.type(quantity, "9");
    await userEvent.click(await button("Send offer"));
    expect(await screen.findByText("Enter a number from 1 to 4.")).toBeVisible();
    await userEvent.clear(quantity);
    await userEvent.type(quantity, "2");
    expect(screen.getByLabelText(/Your total offer/)).toBeInvalid();
    await userEvent.type(screen.getByLabelText(/Your total offer/), "1800.50");
    await userEvent.click(await button("Send offer"));
    await waitFor(() => {
      expect(router.state.location.search).toBe("?tab=sent");
    });
    expect(calls.find((c) => c.method === "POST" && c.path.endsWith("/offers"))?.body).toEqual({
      quantity: 2,
      amount: "1800.50",
      message: null,
      desired_date: null,
      delivery_required: false,
    });
  });

  it("shows not found for a missing listing", async () => {
    mockApi({ ...asGuest, [DETAIL]: () => apiError(404, "listing_not_found") });
    renderApp(`/listing/${card.id}`);
    await screen.findByText("404");
  });
});

describe("offers", () => {
  const RECEIVED = "GET /api/v1/me/offers?role=seller";
  const ACT = `POST /api/v1/offers/${offer().id}/actions`;

  it.each([
    [["accept", "reject", "counter"] as const],
    [["withdraw_counter"] as const],
    [[] as const],
  ])("shows only the allowed actions: %j", async (allowed) => {
    mockApi({
      ...asUser(),
      [RECEIVED]: () => json(200, [offer({ allowed_actions: [...allowed] })]),
    });
    renderApp("/offers");
    await screen.findByText("History");
    for (const [action, text] of Object.entries(ACTION_TEXT.offer)) {
      const shown = screen.queryByRole("button", { name: text }) !== null;
      expect([action, shown]).toEqual([action, (allowed as readonly string[]).includes(action)]);
    }
  });

  it("sends a counter-offer typed inline", async () => {
    const calls = mockApi({
      ...asUser(),
      [RECEIVED]: () => json(200, [offer()]),
      [ACT]: () => json(200, offer({ status: "countered", counter_amount: "1900.00" })),
    });
    renderApp("/offers");
    await userEvent.click(await button("Counter"));
    await userEvent.type(await screen.findByLabelText(/Your total offer/), "1900.123{Enter}");
    expect(await screen.findByText(/at most 2 decimals/)).toBeVisible();
    await userEvent.type(screen.getByLabelText(/Your total offer/), "{Backspace}{Enter}");
    await screen.findByText("Your counter-offer was sent.");
    expect(calls.find((c) => c.method === "POST" && c.path.endsWith("/actions"))?.body).toEqual({
      action: "counter",
      counter_amount: "1900.12",
    });
  });

  it("asks before accepting and explains a conflict", async () => {
    mockApi({
      ...asUser(),
      [RECEIVED]: () => json(200, [offer()]),
      [ACT]: () => apiError(409, "quantity_unavailable"),
    });
    renderApp("/offers");
    await userEvent.click(await button("Accept"));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("You agree to 1,800 USD for 2 animals.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Accept" }));
    expect(await screen.findByText("There aren't that many animals left.")).toBeInTheDocument();
  });
});

describe("orders", () => {
  const BUYING = "GET /api/v1/me/orders?role=buyer";
  const ACT = `POST /api/v1/orders/${order().id}/actions`;

  it("simulates the payment and says it's a demo", async () => {
    const calls = mockApi({
      ...asUser(),
      [BUYING]: () => json(200, [order()]),
      [ACT]: () => json(200, order({ status: "payment_confirmed" })),
    });
    renderApp("/orders");
    await userEvent.click(await button("Pay (Demo)"));
    expect(await screen.findByText(/won't ask for a card/)).toBeVisible();
    await userEvent.click(await button("Pay now (Demo)"));
    expect(await button("Processing (Demo)…")).toBeDisabled();
    await screen.findByText("Demo payment complete. No real money moved.", {}, { timeout: 4000 });
    expect(calls.find((c) => c.path.endsWith("/actions"))?.body).toEqual({ action: "pay_demo" });
  });

  it("shows the buyer no fees, and only the allowed actions", async () => {
    mockApi({ ...asUser(), [BUYING]: () => json(200, [order()]) });
    renderApp("/orders");
    await button("Pay (Demo)");
    await button("Cancel order");
    noButton("Open a dispute");
    noButton("I received them");
    expect(screen.queryByText(/XooloMarket fee/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Request transport" })).not.toBeInTheDocument();
  });

  it("can complete without a review", async () => {
    const calls = mockApi({
      ...asUser(),
      [BUYING]: () =>
        json(200, [order({ status: "received", allowed_actions: ["complete_with_review"] })]),
      [ACT]: () => json(200, order({ status: "completed" })),
    });
    renderApp("/orders");
    await userEvent.click(await button("Complete and review"));
    await userEvent.click(await button("Send and complete"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose an overall rating");
    await userEvent.click(await button("Complete without a review"));
    await screen.findByText("Order complete. Thank you!");
    expect(calls.find((c) => c.path.endsWith("/actions"))?.body).toEqual({
      action: "complete_with_review",
      review: null,
    });
  });
});

it("opens the transport request a notification points to", async () => {
  mockApi({ ...asUser(), "GET /api/v1/delivery-requests/42": () => json(200, []) });
  const { router } = renderApp("/transport?request=42");
  await waitFor(() => {
    expect(router.state.location.pathname + router.state.location.search).toBe(
      "/transport/requests?id=42",
    );
  });
});
