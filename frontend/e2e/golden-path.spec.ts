import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, openPhone, signUp, translator, unique, type Lang } from "./support";

const PHOTO = "../backend/seed_assets/goat-1.webp";

/** SPEC §10: a whole sale by four people, on four phones, entirely through the UI. */
for (const lang of ["so", "en"] as const satisfies Lang[]) {
  test(`golden path in ${lang}`, async ({ browser }) => {
    const t = translator(lang);
    const id = unique();
    const title = `Ri tijaabo ${id}`;
    const exactLocation = `Xerada ${id}`;
    const business = `Gaadiid ${id}`;

    const seller = await openPhone(browser, lang);
    const buyer = await openPhone(browser, lang);
    const driver = await openPhone(browser, lang);
    const admin = await openPhone(browser, lang);

    const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
    const toast = async (page: Page, text: string) => {
      await expect(page.locator("[data-sonner-toast]", { hasText: text }).first()).toBeVisible();
    };
    /** Tap an action, then the same-named button in the sheet that asks to confirm it. */
    const confirm = async (page: Page, name: string) => {
      await button(page, name).click();
      await page.getByRole("dialog").getByRole("button", { name, exact: true }).click();
    };

    await test.step("seller registers and lists animals", async () => {
      await seller.goto("/sell");
      await seller.waitForURL(/\/login\?next=/); // guests are sent to sign in first
      await signUp(seller, t, `Seller ${id}`, "/sell");

      const heading = (step: Parameters<typeof t>[0]) =>
        expect(seller.getByRole("heading", { name: t(step), exact: true })).toBeVisible();
      const next = () => button(seller, t("common.next")).click();

      await heading("sell.step.type");
      await seller.locator("label", { hasText: t("species.goat") }).click();
      await seller.getByLabel(t("sell.sellerType")).selectOption("trader");
      await expectAccessible(seller, "sell: type");
      await next();

      await heading("sell.step.photos");
      await seller.locator("input[type=file]").setInputFiles(PHOTO);
      await expect(button(seller, t("sell.removePhoto", { n: 1 }))).toBeVisible();
      await expectAccessible(seller, "sell: photos");
      await next();

      await heading("sell.step.info");
      await next(); // empty: must be refused and say why
      await expect(seller.getByText(t("form.required")).first()).toBeVisible();
      await expectAccessible(seller, "sell: details with errors");
      await seller.getByLabel(t("listing.sex")).selectOption("mixed");
      await seller.getByLabel(t("listing.purpose")).selectOption("meat");
      await seller.getByLabel(t("sell.quantity")).fill("5");
      await seller.getByLabel(t("sell.title"), { exact: true }).fill(title);
      await next();

      await heading("sell.step.location");
      await seller.getByLabel(t("filter.region")).selectOption("togdheer");
      await seller.getByLabel(t("filter.district")).selectOption("burao");
      await seller.getByLabel(t("sell.phone")).fill("063 411 2233"); // the local way
      await seller.getByLabel(t("sell.exactLocation")).fill(exactLocation);
      await expectAccessible(seller, "sell: location");
      await next();

      await heading("sell.step.price");
      await seller.getByLabel(t("sell.price")).fill("70");
      await seller.getByLabel(t("filter.currency")).selectOption("USD");
      await seller.getByLabel(t("sell.priceType")).selectOption("negotiable");
      await expectAccessible(seller, "sell: price");
      await next();

      await heading("sell.step.health");
      await seller.getByLabel(t("sell.health"), { exact: true }).selectOption("healthy");
      await next();

      await heading("sell.step.preview");
      await expectAccessible(seller, "sell: preview");
      await button(seller, t("sell.publish")).click();
      await toast(seller, t("sell.published"));
      await seller.waitForURL("**/dashboard");
      await expectAccessible(seller, "dashboard");
    });

    await seller.getByRole("link", { name: title }).first().click();
    await seller.waitForURL("**/listing/*");
    const listing = new URL(seller.url()).pathname;

    await test.step("buyer finds it, can't see the contact, and offers", async () => {
      await buyer.goto(`/?q=${encodeURIComponent(title)}`);
      await buyer.getByRole("link", { name: title }).first().click();
      await buyer.waitForURL(`**${listing}`);
      await signUp(buyer, t, `Buyer ${id}`, listing);

      await button(buyer, t("listing.contact")).click();
      await expect(buyer.getByText(t("listing.contactLocked"))).toBeVisible();
      await expectAccessible(buyer, "contact sheet, locked");
      await button(buyer, t("common.close")).click();

      await button(buyer, t("listing.makeOffer")).click();
      const sheet = buyer.getByRole("dialog");
      await sheet.getByLabel(t("offerForm.quantity")).fill("2");
      await sheet.getByLabel(t("offerForm.amount", { currency: "USD" })).fill("120");
      await sheet.getByLabel(t("offerForm.delivery")).check();
      await expectAccessible(buyer, "offer sheet");
      await button(buyer, t("offerForm.submit")).click();
      await toast(buyer, t("offerForm.sent"));
    });

    await test.step("seller counters, buyer accepts", async () => {
      await seller.goto("/offers");
      await expectAccessible(seller, "offers");
      await button(seller, t("offerAction.counter")).click();
      await seller.getByLabel(t("offerForm.amount", { currency: "USD" })).fill("130");
      await button(seller, t("common.send")).click();
      await toast(seller, t("offerDone.counter"));

      await buyer.goto("/offers?tab=sent");
      await confirm(buyer, t("offerAction.accept"));
      await buyer.getByRole("link", { name: t("offers.openOrder") }).click();
      await buyer.waitForURL("**/orders?id=*");
    });
    const order = buyer.url();

    await test.step("buyer pays (Demo) and the contact unlocks", async () => {
      await button(buyer, t("orderAction.pay_demo")).click();
      await expect(buyer.getByText(t("pay.body"))).toBeVisible(); // says it's a simulation
      await expectAccessible(buyer, "payment sheet");
      await button(buyer, t("pay.confirm")).click();
      await toast(buyer, t("orderDone.pay_demo"));

      await button(buyer, t("orders.contactSeller")).click();
      await expect(buyer.getByText("+252634112233")).toBeVisible();
      await expect(buyer.getByText(exactLocation)).toBeVisible();
      await button(buyer, t("common.close")).click();
      await expectAccessible(buyer, "order");
    });

    await test.step("transporter joins and an admin checks them", async () => {
      await signUp(driver, t, `Driver ${id}`, "/transport/profile");
      await driver.getByLabel(t("tp.business")).fill(business);
      await driver.getByLabel(t("tp.phone")).fill("0634555666");
      await driver.getByLabel(t("region.togdheer")).check();
      await expectAccessible(driver, "transporter profile");
      await button(driver, t("common.save")).click();
      await driver.waitForURL("**/transport/requests");

      await admin.goto("/login?next=%2Fadmin%3Ftab%3Dtransporters");
      await admin.getByLabel(t("auth.email")).fill(process.env.E2E_ADMIN_EMAIL ?? "");
      await admin
        .getByLabel(t("auth.password"), { exact: true })
        .fill(process.env.E2E_ADMIN_PASSWORD ?? "");
      await button(admin, t("auth.signIn")).click();
      const row = admin.getByRole("listitem").filter({ hasText: business });
      await row.getByLabel(t("transport.checked")).click();
      await expect(row.getByLabel(t("transport.checked"))).toBeChecked();
      for (const tab of ["transporters", "overview", "listings", "users", "orders", "reports"]) {
        await admin.goto(`/admin?tab=${tab}`);
        await expect(admin.getByRole("heading", { level: 1 })).toBeVisible();
        await admin.waitForLoadState("networkidle");
        await expectAccessible(admin, `admin: ${tab}`);
      }
    });

    await test.step("buyer requests transport, transporter quotes, buyer accepts", async () => {
      await buyer.goto(order);
      await buyer.getByRole("link", { name: t("orders.requestTransport") }).click();
      await buyer
        .getByLabel(business, { exact: true })
        .getByRole("button", { name: t("transport.pick") })
        .click();
      await buyer.getByLabel(t("transport.destination")).fill("Berbera");
      await button(buyer, t("transport.submit")).click();
      await buyer.waitForURL("**/transport/requests?id=*");

      await driver.goto("/transport/requests");
      await expect(driver.getByText(exactLocation)).toHaveCount(0); // not before acceptance
      await button(driver, t("deliveryAction.quote")).click();
      await driver.getByLabel(t("transport.quotePrice", { currency: "USD" })).fill("40");
      await button(driver, t("deliveryAction.quote")).click();
      await toast(driver, t("deliveryDone.quote"));

      await buyer.reload();
      await confirm(buyer, t("deliveryAction.accept_quote"));
      await toast(buyer, t("deliveryDone.accept_quote"));
    });

    await test.step("transporter delivers, seeing the contact only while on the job", async () => {
      await driver.reload();
      await expect(driver.getByText("+252634112233")).toBeVisible();
      await expect(driver.getByText(exactLocation)).toBeVisible();
      await expectAccessible(driver, "transport job");
      await confirm(driver, t("deliveryAction.schedule_pickup"));
      for (const action of ["mark_picked_up", "mark_in_transit", "mark_delivered"] as const) {
        await button(driver, t(`deliveryAction.${action}`)).click();
        await toast(driver, t(`deliveryDone.${action}`));
      }
      await expect(driver.getByText(exactLocation)).toHaveCount(0);
    });

    await test.step("buyer confirms, completes and reviews", async () => {
      await buyer.reload();
      await confirm(buyer, t("deliveryAction.confirm"));
      await toast(buyer, t("deliveryDone.confirm"));
      await buyer.goto(order);
      await button(buyer, t("orderAction.complete_with_review")).click();
      await buyer
        .getByRole("group", { name: t("review.rating"), exact: true })
        .getByText(t("review.stars", { count: 5 }))
        .click({ force: true }); // screen-reader text inside the star's label
      await expectAccessible(buyer, "review sheet");
      await button(buyer, t("review.submit")).click();
      await toast(buyer, t("orderDone.complete_with_review"));
    });

    await test.step("seller sees the fee and the rating", async () => {
      await seller.goto("/orders?tab=selling");
      await expect(seller.getByText(/6\.50/)).toBeVisible(); // 5% of 130
      await expect(seller.getByText(/123\.50/)).toBeVisible();
      await seller.goto(listing);
      await expect(seller.getByText(t("listing.ratingLine", { avg: 5, count: 1 }))).toBeVisible();
    });

    for (const page of [seller, buyer, driver, admin]) await page.close();
  });
}
