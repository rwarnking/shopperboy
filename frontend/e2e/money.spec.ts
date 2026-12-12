import { expect, test } from "@playwright/test";

for (const width of [1280, 390]) {
  test(`household money workflow at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/register");
    await page.getByLabel("Username").fill(`money${width}${Date.now()}`);
    await page.getByLabel("Password").fill("a sufficiently long password");
    await page.getByLabel("Household name").fill("Money home");
    await page.getByLabel("Timezone (IANA)").fill("UTC");
    await page.getByRole("button", { name: "Create account" }).click();
    await page.getByRole("link", { name: "Money", exact: true }).click();
    await page.getByLabel("Account name").fill("Bank");
    await page.getByLabel("Opening amount (€)").fill("100.00");
    await page.getByLabel("Opening date").fill("2026-01-01");
    await page.getByRole("button", { name: "Save account" }).click();
    await expect(page.getByRole("status")).toHaveText("Account saved.");
    await page.getByLabel("Account name").fill("Cash");
    await page.getByLabel("Account type").selectOption("cash");
    await page.getByLabel("Opening amount (€)").fill("0");
    await page.getByLabel("Opening date").fill("2026-01-01");
    await page.getByRole("button", { name: "Save account" }).click();
    await expect(page.getByRole("status")).toHaveText("Account saved.");
    await page
      .getByLabel("Default payment method")
      .selectOption({ label: "Bank" });
    await page.getByRole("button", { name: "Save default" }).click();
    await expect(page.getByRole("status")).toHaveText(
      "Default payment method saved.",
    );
    await page.getByLabel("Category name").fill("Food");
    await page.getByRole("button", { name: "Add category" }).click();
    await expect(page.getByRole("status")).toHaveText("Category added.");
    await page
      .getByLabel("Transaction category")
      .selectOption({ label: "Food" });
    await page.getByLabel("Amount (€)", { exact: true }).fill("10");
    await page.getByLabel("Transaction date").fill("2026-01-01");
    await page.getByLabel("Description", { exact: true }).fill("Groceries");
    await page.getByRole("button", { name: "Save transaction" }).click();
    await expect(page.getByRole("status")).toHaveText("Transaction saved.");
    await page.getByLabel("From account").selectOption({ label: "Bank" });
    await page.getByLabel("To account").selectOption({ label: "Cash" });
    await page.getByLabel("Transfer amount (€)").fill("20");
    await page.getByLabel("Transfer date").fill("2026-01-02");
    await page.getByRole("button", { name: "Record transfer" }).click();
    await expect(page.getByRole("status")).toHaveText("Transfer recorded.");
    await page.getByLabel("Period").selectOption("month");
    await page.getByLabel("Month", { exact: true }).fill("2026-01");
    await page.getByRole("button", { name: "Show period" }).click();
    await expect(
      page.getByText("Period savings: €-10.00", { exact: false }),
    ).toBeVisible();
    await expect(
      page.getByText("Cumulative balance at period end: €90.00"),
    ).toBeVisible();
    await page.getByRole("button", { name: "Correct transaction" }).click();
    await page.getByLabel("Amount (€)", { exact: true }).fill("15");
    await page.getByRole("button", { name: "Save transaction" }).click();
    await expect(
      page.getByText("Cumulative balance at period end: €85.00"),
    ).toBeVisible();
    await page.reload();
    await expect(page.getByText(/Groceries/)).toBeVisible();
  });
}
