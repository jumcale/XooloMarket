import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { api } from "@/api/client";
import { apiError, asGuest, asUser, json, mockApi, renderApp, session } from "@/test/utils";

const emptyInbox = {
  "GET /api/v1/me/notifications": () => json(200, { items: [], unread_count: 0 }),
};

async function fillLogin(password = "xoolomarket-dev") {
  await userEvent.type(await screen.findByLabelText("Iimayl"), "faadumo@example.test");
  await userEvent.type(screen.getByLabelText("Furaha sirta ah"), password);
  const form = screen.getByLabelText("Iimayl").closest("form");
  if (!form) throw new Error("no form");
  await userEvent.click(within(form).getByRole("button", { name: "Gal" }));
}

describe("login", () => {
  it("signs in and returns to the page the user came from", async () => {
    const calls = mockApi({
      ...asGuest,
      ...emptyInbox,
      "POST /api/v1/auth/login": () => json(200, session()),
    });
    const { router } = renderApp("/orders?id=42");
    await fillLogin();
    await waitFor(() => {
      expect(router.state.location.pathname + router.state.location.search).toBe("/orders?id=42");
    });
    expect(calls.find((c) => c.path.endsWith("/login"))?.body).toEqual({
      email: "faadumo@example.test",
      password: "xoolomarket-dev",
    });
    // The token stays in memory: nothing sensitive may reach browser storage (SPEC §3).
    expect(JSON.stringify(localStorage) + JSON.stringify(sessionStorage)).not.toContain("token");
  });

  it("shows a wrong password in the user's language and follows a language switch", async () => {
    mockApi({
      ...asGuest,
      "POST /api/v1/auth/login": () => apiError(401, "invalid_credentials"),
    });
    renderApp("/login");
    await fillLogin("wrong-password");
    expect(await screen.findByText("Iimaylka ama furaha sirta ah ayaa khaldan.")).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "U beddel Ingiriis" }));
    expect(screen.getByRole("alert")).toHaveTextContent("The email or password is incorrect.");
    expect(document.documentElement.lang).toBe("en");
    expect(localStorage.getItem("xm-lang")).toBe("en");
  });

  it("checks the form before asking the server", async () => {
    const calls = mockApi(asGuest);
    renderApp("/register");
    await userEvent.type(await screen.findByLabelText("Iimayl"), "not-an-email");
    await userEvent.type(screen.getByLabelText("Furaha sirta ah"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Samee akoon" }));

    expect(await screen.findByText("Geli iimayl sax ah.")).toBeVisible();
    const password = screen.getByLabelText("Furaha sirta ah");
    expect(password).toHaveAccessibleDescription("Isticmaal ugu yaraan 10 xaraf.");
    expect(password).toBeInvalid();
    expect(calls.every((c) => c.path.endsWith("/refresh"))).toBe(true);
  });
});

describe("register", () => {
  it("creates the account and applies the chosen language", async () => {
    const calls = mockApi({
      ...asGuest,
      ...emptyInbox,
      "POST /api/v1/auth/register": () => json(201, session({ preferred_lang: "en" })),
    });
    renderApp("/register");
    await userEvent.type(await screen.findByLabelText("Magaca oo buuxa"), "Faadumo Cali");
    await userEvent.type(screen.getByLabelText("Iimayl"), "faadumo@example.test");
    await userEvent.type(screen.getByLabelText("Furaha sirta ah"), "xoolomarket-dev");
    await userEvent.selectOptions(screen.getByLabelText("Luqadda aad door bidayso"), "en");
    await userEvent.click(screen.getByRole("button", { name: "Samee akoon" }));

    await screen.findByRole("button", { name: "Account menu" });
    expect(calls.find((c) => c.path.endsWith("/register"))?.body).toMatchObject({
      preferred_lang: "en",
    });
  });
});

describe("session", () => {
  it("keeps the language chosen on this device over the account's", async () => {
    localStorage.setItem("xm-lang", "so");
    mockApi(asUser({ preferred_lang: "en" }));
    renderApp("/");
    await screen.findByRole("button", { name: "Menu-ga akoonka" });
  });

  it("signs out, clears cached data and says so", async () => {
    mockApi({
      ...asUser(),
      "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }),
    });
    const { queryClient } = renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Menu-ga akoonka" }));
    queryClient.setQueryData(["private"], "secret");
    await userEvent.click(await screen.findByRole("menuitem", { name: "Ka bax" }));

    await screen.findByRole("link", { name: "Gal" });
    expect(queryClient.getQueryData(["private"])).toBeUndefined();
    expect(await screen.findByText("Waad ka baxday.")).toBeInTheDocument();
  });

  it("doesn't pretend to sign out when the server couldn't be reached", async () => {
    mockApi({
      ...asUser(),
      "POST /api/v1/auth/logout": () => {
        throw new TypeError("Failed to fetch");
      },
    });
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Menu-ga akoonka" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Ka bax" }));
    expect(await screen.findByText(/XooloMarket lama gaadhi karo/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Gal" })).not.toBeInTheDocument();
  });

  it("returns to login when the session ends while the app is open", async () => {
    let refreshes = 0;
    mockApi({
      ...emptyInbox,
      "POST /api/v1/auth/refresh": () =>
        ++refreshes === 1 ? json(200, session()) : apiError(401, "refresh_invalid"),
      "GET /api/v1/me/dashboard": () => apiError(401, "invalid_token"),
    });
    const { router } = renderApp("/dashboard");
    await screen.findByRole("heading", { name: "Boggayga" });
    await expect(api.get("/api/v1/me/dashboard")).rejects.toMatchObject({ status: 401 });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/login");
    });
  });
});
