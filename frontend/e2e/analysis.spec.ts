import { expect, test } from "@playwright/test";

async function register(page: import("@playwright/test").Page) {
  await page.goto("/register");
  await page.getByLabel("Username").fill(`analysis${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Analysis home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
}

test("shows recorded media in the dashboard and filtered analysis", async ({
  page,
}) => {
  await register(page);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Recorded balance: unavailable")).toBeVisible();
  await page.getByRole("link", { name: "Media", exact: true }).click();
  await page.getByRole("button", { name: "Add media" }).click();
  await page.getByLabel("Title", { exact: true }).fill("Analysis film");
  await page.getByRole("button", { name: "Save media" }).click();
  await page.getByLabel("Start time (UTC)").fill("2026-03-01T12:00");
  await page.getByLabel("Session duration (minutes)").fill("34");
  await page.getByRole("button", { name: "Save session" }).click();
  await page.getByRole("link", { name: "Analysis", exact: true }).click();
  const filters = page
    .locator("form")
    .filter({ has: page.getByRole("heading", { name: "Filters" }) });
  await filters.getByLabel("From").fill("2026-03-01");
  await filters.getByLabel("To").fill("2026-03-31");
  await filters.getByRole("button", { name: "Apply filters" }).click();
  await expect(
    page.getByText("movie: 34 minutes across 1 sessions"),
  ).toBeVisible();
  await expect(
    page.getByRole("img", { name: /Media time by type/ }),
  ).toBeVisible();
});

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("opens and filters analysis by touch", async ({ page }) => {
    await register(page);
    await page.getByRole("button", { name: "Create account" }).tap();
    await page.getByRole("link", { name: "Analysis", exact: true }).tap();
    await expect(
      page.getByRole("heading", { name: "Financial overview" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Apply filters" }).tap();
    await expect(
      page.getByText(/Transaction and purchase dates use/),
    ).toBeVisible();
  });
});
