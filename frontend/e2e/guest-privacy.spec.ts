import { expect, test, type APIRequestContext } from "@playwright/test";

import { expectAccessible, openPhone, PASSWORD, translator, unique } from "./support";

/** An account and a way to call the API as that person. */
async function member(request: APIRequestContext, name: string) {
  const signup = await request.post("/api/v1/auth/register", {
    data: {
      email: `${name}@e2e.test`,
      password: PASSWORD,
      full_name: name,
      preferred_lang: "en",
    },
  });
  expect(signup.status()).toBe(201);
  const { access_token } = (await signup.json()) as { access_token: string };
  return async (path: string, data: object) => {
    const resp = await request.post(`/api/v1${path}`, {
      data,
      headers: { Authorization: `Bearer ${access_token}` },
    });
    expect(resp.ok(), `${path}: ${await resp.text()}`).toBe(true);
    return (await resp.json()) as { id: string; order_id?: string; order_number?: string };
  };
}

test("a signed-out visitor sees no orders, offers, phones or exact locations", async ({
  browser,
  request,
}) => {
  const id = unique();
  const seller = await member(request, `privseller${id}`);
  const buyer = await member(request, `privbuyer${id}`);
  const listing = await seller("/listings", {
    seller_type: "trader",
    title: `Private check ${id}`,
    species: "sheep",
    sex: "mixed",
    purpose: "meat",
    quantity: 3,
    price: "100.00",
    currency: "USD",
    price_type: "negotiable",
    region: "togdheer",
    district: "burao",
    contact_phone: "252637654321",
    exact_location: `Hidden pen ${id}`,
    publish: true,
  });
  const offer = await buyer(`/listings/${listing.id}/offers`, {
    amount: "91.37",
    quantity: 1,
    message: `Secret message ${id}`,
  });
  const accepted = await seller(`/offers/${offer.id}/actions`, { action: "accept" });
  const orderId = accepted.order_id ?? "";
  expect(orderId).not.toBe("");
  const order = await buyer(`/orders/${orderId}/actions`, { action: "pay_demo" });

  const secrets = [
    "252637654321",
    `Hidden pen ${id}`,
    `Secret message ${id}`,
    "91.37",
    offer.id,
    orderId,
    order.order_number ?? "missing",
    `privbuyer${id}`,
  ];
  const expectNoSecrets = (text: string, where: string) => {
    for (const secret of secrets) expect(text, where).not.toContain(secret);
  };

  const t = translator("en");
  const page = await openPhone(browser, "en");
  // Not only what's drawn: everything the server sends to the visitor's phone.
  const bodies: Promise<void>[] = [];
  page.on("response", (response) => {
    if (!new URL(response.url()).pathname.startsWith("/api/")) return;
    bodies.push(
      response.text().then(
        (text) => {
          expectNoSecrets(text, response.url());
        },
        () => undefined, // the page moved on before the body arrived
      ),
    );
  });

  await test.step("public pages work and leak nothing", async () => {
    const paths = [
      "/",
      `/?q=${id}`,
      `/listing/${listing.id}`,
      "/transport",
      "/market-prices",
      "/procurement",
    ];
    for (const path of paths) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expectNoSecrets(await page.content(), path);
    }
    await page.goto(`/listing/${listing.id}`);
    await expect(page.getByRole("heading", { name: `Private check ${id}` })).toBeVisible();
    await page.getByRole("button", { name: t("listing.contact") }).click();
    await page.waitForURL(/\/login\?next=/);
  });

  await test.step("private pages ask for a sign-in", async () => {
    const paths = [
      "/dashboard",
      "/offers",
      `/offers?id=${offer.id}`,
      "/orders",
      `/orders?id=${orderId}`,
      "/transport/requests",
      "/sell",
      `/sell/${listing.id}/edit`,
    ];
    for (const path of paths) {
      await page.goto(path);
      await page.waitForURL(/\/login\?next=/);
    }
  });

  await test.step("/admin is a 403", async () => {
    await page.goto("/admin");
    await expect(page.getByText("403", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: t("forbidden.title") })).toBeVisible();
    await expectAccessible(page, "403 page");
  });

  await test.step("the API refuses the same things directly", async () => {
    const guest = await browser.newContext();
    const paths = [
      `/listings/${listing.id}/contact`,
      `/offers/${offer.id}`,
      `/orders/${orderId}`,
      "/me/offers",
      "/me/orders",
      "/me/listings",
      "/me/dashboard",
      "/me/notifications",
      "/me/delivery-requests",
      "/delivery-requests/open",
      "/admin/overview",
      "/admin/listings",
      "/admin/users",
      "/admin/orders",
      "/admin/reports",
      "/admin/transporters",
    ];
    for (const path of paths) {
      const resp = await guest.request.get(`/api/v1${path}`);
      expect(resp.status(), path).toBe(401);
      expectNoSecrets(await resp.text(), path);
    }
    await guest.close();
  });

  await Promise.all(bodies);
  expect(bodies.length).toBeGreaterThan(5);
  await page.close();
});
