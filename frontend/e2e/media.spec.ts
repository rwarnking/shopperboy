import { expect, test } from "@playwright/test";

test("tracks episode sessions, explicit progress, completion and ratings", async ({
  page,
}) => {
  await page.goto("/register");
  await page.getByLabel("Username").fill(`media${Date.now()}`);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill("Media home");
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("link", { name: "Media", exact: true }).click();
  await page.getByRole("button", { name: "Add media" }).click();
  await page.getByLabel("Media type").selectOption("series");
  await page.getByLabel("Title", { exact: true }).fill("The show");
  await page.getByRole("button", { name: "Save media" }).click();
  await page.getByRole("button", { name: "Add season" }).click();
  await page.getByLabel("Title", { exact: true }).fill("Season one");
  await page.getByLabel("Number (optional)").fill("1");
  await page.getByRole("button", { name: "Save media" }).click();
  await page.getByRole("button", { name: "Add episode" }).click();
  await page.getByLabel("Title", { exact: true }).fill("Pilot");
  await page.getByLabel("Number (optional)").fill("1");
  await page.getByLabel("Total duration (minutes, optional)").fill("80");
  await page.getByRole("button", { name: "Save media" }).click();
  await page.getByLabel("Start time (UTC)").fill("2026-01-03T12:00");
  await page.getByLabel("Session duration (minutes)").fill("34");
  await page.getByLabel("Progress position (minutes, optional)").fill("34");
  await page.getByRole("button", { name: "Save session" }).click();
  await expect(page.getByText("Time spent: 34 minutes")).toBeVisible();
  await expect(page.getByText("Progress: 34/80 minutes (42.5%)")).toBeVisible();
  await page.getByLabel("Session duration (minutes)").fill("50");
  await page.getByRole("button", { name: "Save session" }).click();
  await expect(page.getByText("Time spent: 84 minutes")).toBeVisible();
  await expect(page.getByText("Not completed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit media or completion" }).click();
  await page.getByLabel("Number (optional)").fill("2");
  await page.getByLabel("Completed manually").check();
  await page.getByRole("button", { name: "Save media" }).click();
  await expect(page.getByText("Completed", { exact: true })).toBeVisible();
  await page.getByLabel("Rating (0–10)").fill("9");
  await page.getByRole("button", { name: "Save rating" }).click();
  await expect(page.getByText("Newest: 9/10")).toBeVisible();
  await page.getByRole("button", { name: "Back to parent" }).click();
  await expect(
    page.getByRole("heading", { name: "Season one (season)" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "2. Pilot" })).toBeVisible();
  await expect(page.getByText("Time spent: 84 minutes")).toBeVisible();
});

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("adds media with touch", async ({ page }) => {
    await page.goto("/register");
    await page.getByLabel("Username").fill(`phone${Date.now()}`);
    await page.getByLabel("Password").fill("a sufficiently long password");
    await page.getByLabel("Household name").fill("Phone home");
    await page.getByLabel("Timezone (IANA)").fill("UTC");
    await page.getByRole("button", { name: "Create account" }).tap();
    await page.getByRole("link", { name: "Media", exact: true }).tap();
    await page.getByRole("button", { name: "Add media" }).tap();
    await page.getByLabel("Media type").selectOption("book");
    await page.getByLabel("Title", { exact: true }).fill("A book");
    await page.getByRole("button", { name: "Save media" }).tap();
    await expect(
      page.getByRole("heading", { name: "A book (book)" }),
    ).toBeVisible();
  });
});
