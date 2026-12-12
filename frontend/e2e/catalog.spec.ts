import { expect, test } from "@playwright/test";

for (const viewport of [
  { width: 1280, height: 800 },
  { width: 390, height: 844 },
]) {
  test(`catalog proposals and ratings at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/register");
    await page
      .getByLabel("Username")
      .fill(`catalog${viewport.width}${Date.now()}`);
    await page.getByLabel("Password").fill("a sufficiently long password");
    await page.getByLabel("Household name").fill("Catalog home");
    await page.getByLabel("Timezone (IANA)").fill("UTC");
    await page.getByRole("button", { name: "Create account" }).click();
    await page.getByRole("link", { name: "Catalog and ratings" }).click();
    await page.getByRole("button", { name: "Apple", exact: true }).click();
    await page.getByLabel("Rating (0–10)").fill("9");
    await page.getByLabel("Comment").fill("Crisp");
    await page.getByRole("button", { name: "Save rating" }).click();
    await expect(page.getByText("Newest: 9/10")).toBeVisible();
    await page.getByText("Rating history").click();
    await expect(page.getByText(/Created .*modified/)).toBeVisible();
    await page
      .getByRole("button", { name: "Propose grocery", exact: true })
      .click();
    await page.getByLabel("Name", { exact: true }).fill("Dragon fruit");
    await page
      .getByRole("combobox", { name: "Category", exact: true })
      .last()
      .selectOption({ label: "Fruit" });
    await page.getByRole("button", { name: "Submit proposal" }).click();
    await expect(
      page.getByText(/create item "Dragon fruit" — pending/),
    ).toBeVisible();
    await page.getByRole("button", { name: "Propose product" }).click();
    await page.getByLabel("Name", { exact: true }).fill("Sample apple");
    await expect(page.getByLabel("General grocery ID")).toHaveValue("1");
    await page.getByLabel("Brand").fill("Example");
    await page.getByRole("button", { name: "Submit proposal" }).click();
    await expect(
      page.getByText(/create product "Sample apple" — pending/),
    ).toBeVisible();
    await page.reload();
    await expect(
      page.getByText(/create item "Dragon fruit" — pending/),
    ).toBeVisible();
    await page.getByRole("button", { name: "Apple", exact: true }).click();
    await expect(page.getByText("Newest: 9/10")).toBeVisible();
  });
}
