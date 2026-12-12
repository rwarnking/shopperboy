import { expect, test } from "@playwright/test";

test("recurring rule records an occurrence and allows correction", async ({
  page,
}) => {
  await page.goto("/register");
  await page.getByLabel("Username").fill(`recurring${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Recurring home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Money", exact: true }).click();
  await page.getByLabel("Account name").fill("Bank");
  await page.getByLabel("Opening date").fill("2019-01-01");
  await page.getByRole("button", { name: "Save account" }).click();
  await page.getByLabel("Category name").fill("Pay");
  await page.getByRole("button", { name: "Add category" }).click();

  const recurring = page
    .getByRole("heading", { name: "Recurring finances" })
    .locator("..");
  await recurring.getByLabel("Name", { exact: true }).fill("Salary");
  await recurring
    .getByRole("combobox", { name: "Type", exact: true })
    .selectOption("income");
  await recurring
    .getByRole("combobox", { name: "Account", exact: true })
    .selectOption({ label: "Bank" });
  await recurring
    .getByRole("combobox", { name: "Category", exact: true })
    .selectOption({ label: "Pay" });
  await recurring.getByLabel("Recurring amount (€)").fill("100");
  await recurring.getByLabel("Start date").fill("2020-01-01");
  await recurring.getByLabel("End date (optional)").fill("2020-01-01");
  await recurring.getByRole("button", { name: "Save recurring rule" }).click();
  await expect(recurring.getByRole("status")).toHaveText(
    "Recurring rule saved.",
  );
  await expect(page.getByText(/recurring rule #/)).toBeVisible();
  await page.getByRole("button", { name: "Correct transaction" }).click();
  await page.getByLabel("Amount (€)", { exact: true }).fill("120");
  await page.getByRole("button", { name: "Save transaction" }).click();
  await page.getByRole("button", { name: "Correction history" }).last().click();
  await expect(page.getByText(/Previously:.*100.00/)).toBeVisible();
});
