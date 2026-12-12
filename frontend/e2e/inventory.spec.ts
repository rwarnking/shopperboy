import { expect, test } from "@playwright/test";

test("inventory converts consumption and prevents invalid stock", async ({
  page,
}) => {
  await page.goto("/register");
  await page.getByLabel("Username").fill(`inventory${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Inventory home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Inventory", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Grocery", exact: true })
    .selectOption({ label: "Apple" });
  const manual = page.locator("form").filter({
    has: page.getByRole("button", { name: "Add stock", exact: true }),
  });
  await manual.getByLabel("Quantity").fill("1.5");
  await manual.getByRole("combobox", { name: "Unit" }).selectOption("l");
  await manual.getByLabel("Acquisition date").fill("2026-01-02");
  await page.getByRole("button", { name: "Add stock", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Stock added");
  await page
    .getByRole("combobox", { name: "Entry", exact: true })
    .selectOption({ label: "Apple — 1.5 l (2026-01-02)" });
  const change = page
    .locator("form")
    .filter({ has: page.getByRole("button", { name: "Record change" }) });
  await change.getByLabel("Quantity").fill("250");
  await change.getByRole("combobox", { name: "Unit" }).selectOption("ml");
  await page.getByRole("button", { name: "Record change" }).click();
  await expect(page.getByText(/Apple — 1.25 l — In stock/)).toBeVisible();
  await change.getByLabel("Quantity").fill("2000");
  await page.getByRole("button", { name: "Record change" }).click();
  await expect(page.getByRole("alert")).toContainText("insufficient");
  await page.getByRole("button", { name: "History", exact: true }).click();
  await expect(page.getByText(/consumption: 250 ml/)).toBeVisible();
});
