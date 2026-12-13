import { expect, test } from "@playwright/test";

test("layouts adapt from phone to wide desktop", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/register");
  await page.getByLabel("Username").fill(`responsive${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Responsive home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByText("Your role: read-and-write")).toBeVisible();

  const grid = page.locator(".settings-grid");
  const cards = grid.locator(":scope > .card");
  const noPageOverflow = async () =>
    page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

  expect(await noPageOverflow()).toBe(true);
  expect(await grid.evaluate((element) => getComputedStyle(element).display)).toBe("grid");
  expect(await page.locator(".form").first().evaluate(
    (element) => getComputedStyle(element).display,
  )).toBe("grid");
  const phoneFirst = await cards.nth(0).boundingBox();
  const phoneSecond = await cards.nth(1).boundingBox();
  expect(phoneSecond!.y).toBeGreaterThan(phoneFirst!.y);

  await page.setViewportSize({ width: 768, height: 900 });
  const tabletFirst = await cards.nth(0).boundingBox();
  const tabletSecond = await cards.nth(1).boundingBox();
  expect(tabletSecond!.y).toBe(tabletFirst!.y);
  expect(await noPageOverflow()).toBe(true);

  for (const width of [1920, 2560]) {
    await page.setViewportSize({ width, height: 1000 });
    const main = await page.locator("main").boundingBox();
    const first = await cards.nth(0).boundingBox();
    const second = await cards.nth(1).boundingBox();
    expect(main!.width).toBeGreaterThan(1100);
    expect(main!.width).toBeLessThanOrEqual(1600);
    expect(second!.y).toBe(first!.y);
    expect(await noPageOverflow()).toBe(true);
  }

  await page.setViewportSize({ width: 320, height: 800 });
  await page.getByRole("link", { name: "Recipes", exact: true }).click();
  const calendar = page.getByRole("region", { name: "Meal calendar" });
  await expect(calendar).toBeVisible();
  await calendar.locator("th").first().evaluate((cell) => {
    cell.textContent = "Long-calendar-column".repeat(10);
  });
  expect(await calendar.evaluate((element) => element.scrollWidth > element.clientWidth)).toBe(true);
  await calendar.focus();
  await expect(calendar).toBeFocused();
  expect(await noPageOverflow()).toBe(true);
});
