import { expect, test } from "@playwright/test";

test("shopping plans and purchase records remain distinct", async ({
  page,
}) => {
  await page.goto("/register");
  await page.getByLabel("Username").fill(`shop${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Shopping home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Money", exact: true }).click();
  await page.getByLabel("Account name").fill("Bank");
  await page.getByLabel("Opening date").fill("2026-01-01");
  await page.getByRole("button", { name: "Save account" }).click();
  await page.getByLabel("Category name").fill("Food");
  await page.getByRole("button", { name: "Add category" }).click();
  await page.getByLabel("Payment account").selectOption({ label: "Bank" });
  await page.getByLabel("Transaction category").selectOption({ label: "Food" });
  await page.getByLabel("Amount (€)", { exact: true }).fill("8");
  await page.getByLabel("Description", { exact: true }).fill("Groceries");
  await page.getByRole("button", { name: "Save transaction" }).click();
  await page.getByRole("link", { name: "Shopping", exact: true }).click();
  await page.getByLabel("List name", { exact: true }).fill("Weekly");
  await page.getByRole("button", { name: "Create list" }).click();
  await page
    .getByRole("combobox", { name: "General grocery" })
    .selectOption({ label: "Apple — Fruit" });
  await page.getByLabel("Planned quantity").fill("0.5");
  await page.getByRole("button", { name: "Save shopping item" }).click();
  await expect(page.getByRole("alert")).toContainText("whole numbers");
  await page.getByLabel("Planned quantity").fill("2");
  await page.getByRole("button", { name: "Save shopping item" }).click();
  await page.getByRole("button", { name: "Complete", exact: true }).click();
  await expect(page.getByRole("status")).toContainText(
    "no purchase was created",
  );
  await expect(page.getByText("No purchases recorded.")).toBeVisible();
  await page.getByRole("button", { name: "Reopen", exact: true }).click();
  await page.getByRole("button", { name: "Archive item" }).click();
  await page.getByLabel("Show archived plans").check();
  await page
    .getByRole("combobox", { name: "Shopping list", exact: true })
    .selectOption({ label: "Weekly" });
  await page.getByRole("button", { name: "Restore item" }).click();
  const expense = page.getByRole("combobox", { name: "Expense", exact: true });
  const expenseId = await expense
    .getByRole("option", { name: /Groceries/ })
    .getAttribute("value");
  if (!expenseId) throw new Error("Expense option was not found.");
  await expense.selectOption(expenseId);
  await page.getByLabel("Purchase description").fill("Unidentified groceries");
  await page.getByLabel("Purchased quantity").fill("1");
  await page.getByLabel("Total paid (€)").fill("8");
  await page.getByRole("button", { name: "Save purchase item" }).click();
  await expect(
    page.getByText(/Unidentified groceries, 1 count, total €8.00/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Correct purchase" }).click();
  await page.getByLabel("Total paid (€)").fill("7");
  await page.getByRole("button", { name: "Save purchase item" }).click();
  await page
    .getByRole("button", { name: "Purchase correction history" })
    .click();
  await expect(page.getByText(/Previously:.*€8.00/)).toBeVisible();
});
