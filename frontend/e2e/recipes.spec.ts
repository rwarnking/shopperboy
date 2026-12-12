import { expect, test } from "@playwright/test";

test("planned meals suggest shortages and cooking consumes stock", async ({
  page,
}) => {
  await page.goto("/register");
  await page.getByLabel("Username").fill(`recipes${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Recipe home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Shopping", exact: true }).click();
  await page.getByLabel("List name", { exact: true }).fill("Weekly");
  await page.getByRole("button", { name: "Create list" }).click();
  await page.getByRole("link", { name: "Inventory", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Grocery", exact: true })
    .selectOption({ label: "Apple" });
  const stockForm = page.locator("form").filter({
    has: page.getByRole("button", { name: "Add stock", exact: true }),
  });

  await stockForm.getByLabel("Quantity").fill("250");
  await stockForm.getByRole("combobox", { name: "Unit" }).selectOption("g");
  await stockForm.getByLabel("Acquisition date").fill("2026-01-02");
  await page.getByRole("button", { name: "Add stock", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Stock added");

  await page.getByRole("link", { name: "Recipes", exact: true }).click();
  await page.getByLabel("Recipe name").fill("Apple bowl");
  await page.getByLabel("Instructions").fill("Mix.");
  await page
    .getByRole("combobox", { name: "Ingredient grocery" })
    .selectOption({ label: "Apple" });
  await page.getByLabel("Ingredient quantity").fill("500");
  await page
    .getByRole("combobox", { name: "Ingredient unit" })
    .selectOption("g");
  await page.getByRole("button", { name: "Add ingredient" }).click();
  await page.getByRole("button", { name: "Save recipe" }).click();
  await expect(page.getByRole("status")).toContainText("Recipe saved");
  await page.getByLabel("Meal date").fill("2026-03-01");
  await page.getByRole("button", { name: "Save meal" }).click();
  await expect(page.getByText(/missing 250 g/)).toBeVisible();
  await page
    .getByRole("button", { name: "Review missing ingredients" })
    .click();
  await expect(page.getByText(/Apple bowl — Apple: 250 g/)).toBeVisible();
  await page
    .getByRole("combobox", { name: "Shopping list", exact: true })
    .selectOption({ label: "Weekly" });
  await page.getByRole("button", { name: "Add selected to list" }).click();
  await expect(page.getByRole("status")).toContainText("suggestions added");
  await page.getByRole("link", { name: "Inventory", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Entry", exact: true })
    .selectOption({ label: "Apple — 250 g (2026-01-02)" });
  await page
    .getByRole("combobox", { name: "Operation" })
    .selectOption("addition");
  const change = page
    .locator("form")
    .filter({ has: page.getByRole("button", { name: "Record change" }) });
  await change.getByLabel("Quantity").fill("250");
  await page.getByRole("button", { name: "Record change" }).click();
  await page.getByRole("link", { name: "Recipes", exact: true }).click();
  await page.getByRole("button", { name: "Review cooking" }).click();
  await page.getByRole("button", { name: "Record cooking" }).click();
  await expect(page.getByRole("status")).toContainText("inventory consumed");
  await expect(page.getByRole("cell", { name: /Cooked/ })).toBeVisible();
  await page.getByRole("link", { name: "Inventory", exact: true }).click();
  await expect(page.getByText(/Apple — 0 g — Depleted/)).toBeVisible();
});
