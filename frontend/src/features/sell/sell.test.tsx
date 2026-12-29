import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { listing } from "@/test/fixtures";
import { apiError, asUser, json, mockApi, renderApp } from "@/test/utils";

const click = async (name: string) => {
  await userEvent.click(await screen.findByRole("button", { name }));
};
const type = async (label: string | RegExp, text: string) => {
  const field = await screen.findByLabelText(label);
  await userEvent.clear(field);
  await userEvent.type(field, text);
};
const choose = async (label: string, value: string) => {
  await userEvent.selectOptions(await screen.findByLabelText(label), value);
};
const step = (name: string) => screen.findByRole("heading", { level: 2, name });

const dashboard = {
  "GET /api/v1/me/dashboard": () => apiError(503, "db_unavailable"),
  "GET /api/v1/me/listings": () => json(200, []),
  "GET /api/v1/me/offers": () => json(200, []),
  "GET /api/v1/me/orders": () => json(200, []),
  "GET /api/v1/me/favorites": () => json(200, []),
};

/** A stand-in for XMLHttpRequest that reports progress and answers with `status`. */
function mockUpload(statuses: number[]) {
  const tokens: (string | undefined)[] = [];
  class FakeXhr {
    upload: { onprogress?: (e: unknown) => void } = {};
    onload = () => undefined;
    onerror = () => undefined;
    status = 0;
    responseText = "";
    #token: string | undefined;
    open() {
      return undefined;
    }
    setRequestHeader(_: string, value: string) {
      this.#token = value;
    }
    send() {
      tokens.push(this.#token);
      this.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 2 });
      this.status = statuses.shift() ?? 500;
      this.responseText = JSON.stringify(
        this.status === 201
          ? { storage_key: "k1", url: "/media/k1", thumb_url: "/media/k1t", width: 8, height: 6 }
          : { code: this.status === 401 ? "invalid_token" : "invalid_image", message: "" },
      );
      setTimeout(this.onload, 0);
    }
  }
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  URL.createObjectURL = () => "blob:preview";
  URL.revokeObjectURL = () => undefined;
  return tokens;
}

beforeEach(() => {
  localStorage.setItem("xm-lang", "en");
});

describe("sell wizard", () => {
  it("walks the 7 steps, checks each one, and publishes", async () => {
    const tokens = mockUpload([401, 201]);
    let refreshes = 0;
    const calls = mockApi({
      ...asUser({ phone: "252634110002" }),
      ...dashboard,
      "POST /api/v1/auth/refresh": () =>
        json(200, {
          access_token: `token-${String(++refreshes)}`,
          token_type: "bearer",
          expires_in: 900,
          user: {
            id: "u",
            full_name: "Cali",
            email: "c@example.test",
            role: "user",
            preferred_lang: "en",
            phone: "252634110002",
          },
        }),
      "POST /api/v1/listings": () => json(201, listing({ is_owner: true })),
    });
    const { router } = renderApp("/sell?step=6"); // can't skip ahead
    await step("Type");
    await click("Next");
    expect(await screen.findAllByText("Fill in this field.")).toHaveLength(2);
    await userEvent.click(screen.getByRole("radio", { name: "Camels" }));
    await choose("You are a", "pastoralist");
    await click("Next");

    await step("Photos");
    await userEvent.upload(
      screen.getByLabelText("Add photos"),
      new File(["x"], "camel.jpg", { type: "image/jpeg" }),
    );
    await screen.findByRole("button", { name: "Remove photo 1" });
    expect(tokens).toEqual(["Bearer token-1", "Bearer token-2"]); // expired once, then retried
    await click("Next");

    await step("Details");
    await choose("Sex", "female");
    await choose("Purpose", "milk");
    await type("Title", "ab");
    await click("Next");
    expect(await screen.findByText("This is too short.")).toBeVisible();
    await type("Title", "Siifdaar milk camel");
    await click("Next");

    await step("Location");
    expect(screen.getByText(/shown only to buyers with a confirmed order/)).toBeVisible();
    await choose("Region", "togdheer");
    await choose("District", "burao");
    await choose("Region", "sool"); // changing the region clears the district
    await click("Next");
    expect(await screen.findByText("Choose a district.")).toBeVisible();
    await choose("District", "hudun");
    await click("Next");

    await step("Price");
    await type("Price per animal", "950.50");
    await click("Next");
    await step("Health");
    expect(screen.getByText(/You can't upload documents here yet/)).toBeVisible();
    await click("Next");
    await step("Preview");
    expect(router.state.location.search).toBe("?step=7");

    await router.navigate(-1); // the phone's Back button
    await step("Health");
    await click("Next");
    await click("Publish");
    await screen.findByText("Your listing is live.");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/dashboard");
    });
    expect(calls.find((c) => c.path === "/api/v1/listings")?.body).toEqual({
      species: "camel",
      seller_type: "pastoralist",
      title: "Siifdaar milk camel",
      breed: null,
      sex: "female",
      age_years: null,
      weight_kg: null,
      color: null,
      purpose: "milk",
      quantity: 1,
      description: "",
      video_url: null,
      region: "sool",
      district: "hudun",
      public_location: null,
      contact_phone: "252634110002",
      exact_location: null,
      price: "950.50",
      currency: "USD",
      price_type: "negotiable",
      delivery_available: false,
      health_status: "unknown",
      photo_keys: ["k1"],
      publish: true,
    });
  }, 30_000);

  it("removes a photo the server refuses, and hides the assistant when it's off", async () => {
    mockUpload([422]);
    mockApi({
      ...asUser(),
      "POST /api/v1/listings/ai-text": () => apiError(503, "ai_unavailable"),
    });
    renderApp("/sell");
    await step("Type");
    await userEvent.click(screen.getByRole("radio", { name: "Goats" }));
    await choose("You are a", "farmer");
    await click("Next");
    await step("Photos");
    await userEvent.upload(
      screen.getByLabelText("Add photos"),
      new File(["x"], "broken.jpg", { type: "image/jpeg" }),
    );
    expect(await screen.findByText(/broken.jpg: This photo couldn't be read/)).toBeInTheDocument();
    expect(screen.queryByRole("listitem", { name: /photo/ })).not.toBeInTheDocument();
    await click("Next");
    await step("Details");
    await click("Write a title and description for me");
    await screen.findByText("The writing assistant isn't available right now.");
    expect(screen.queryByRole("button", { name: /Write a title/ })).not.toBeInTheDocument();
  });

  it("asks before throwing away what was typed", async () => {
    mockApi({ ...asUser(), ...dashboard });
    const { router } = renderApp("/sell");
    await step("Type");
    await userEvent.click(screen.getByRole("radio", { name: "Goats" }));
    void router.navigate("/dashboard");
    await screen.findByRole("dialog", { name: "Leave without saving?" });
    expect(router.state.location.pathname).toBe("/sell");
    await click("Leave");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/dashboard");
    });
  });
});

it("edits without sending the fixed species or currency", async () => {
  const mine = listing({ is_owner: true });
  const calls = mockApi({
    ...asUser(),
    ...dashboard,
    [`GET /api/v1/listings/${mine.id}`]: () => json(200, mine),
    [`GET /api/v1/listings/${mine.id}/contact`]: () =>
      json(200, { phone: "252634110002", exact_location: null, whatsapp_url: "https://wa.me/1" }),
    [`PATCH /api/v1/listings/${mine.id}`]: () => json(200, mine),
  });
  renderApp(`/sell/${mine.id}/edit?step=5`);
  await step("Price");
  await type("Price per animal", "900");
  await click("Next");
  await step("Health");
  await click("Next");
  await click("Save changes");
  await screen.findByText("Saved.");
  const body = calls.find((c) => c.method === "PATCH")?.body as Record<string, unknown>;
  expect(body).toMatchObject({ price: "900", contact_phone: "252634110002", breed: "Siifdaar" });
  expect(Object.keys(body)).not.toEqual(expect.arrayContaining(["species"]));
  expect(Object.keys(body)).not.toEqual(expect.arrayContaining(["currency"]));
});
