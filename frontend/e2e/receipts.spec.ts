import { expect, test } from "@playwright/test";

test("manual receipts require review and preserve unitemized spending", async ({
  page,
}) => {
  await page.goto("/register");
  await page.getByLabel("Username").fill(`receipt${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Receipts home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Money", exact: true }).click();
  await page.getByLabel("Account name").fill("Bank");
  await page.getByLabel("Opening date").fill("2026-01-01");
  await page.getByRole("button", { name: "Save account" }).click();
  await page.getByLabel("Category name").fill("Food");
  await page.getByRole("button", { name: "Add category" }).click();
  await page.getByRole("link", { name: "Receipts", exact: true }).click();
  await page.getByLabel("Store", { exact: true }).fill("Corner shop");
  await page.getByLabel("Date", { exact: true }).fill("2026-01-03");
  await page.getByLabel("Total (€)", { exact: true }).fill("5.00");
  await page.getByLabel("Payment account").selectOption({ label: "Bank" });
  await page.getByLabel("Expense category").selectOption({ label: "Food" });
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Unknown apple");
  await page.getByLabel("Total paid (€)").fill("6.00");
  await expect(page.getByText("Items exceed the receipt total.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Confirm receipt" }),
  ).toBeDisabled();
  await page.getByLabel("Total paid (€)").fill("3.00");
  await expect(
    page.getByText("Itemized: €3.00; unitemized: €2.00"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Confirm receipt" }).click();
  await expect(page.getByRole("status")).toContainText("Receipt confirmed");
  await expect(page.getByText(/Unknown apple: 1 count, €3.00/)).toContainText(
    "unidentified",
  );
});
