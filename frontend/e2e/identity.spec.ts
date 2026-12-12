import { expect, test, type Page } from "@playwright/test";

async function register(page: Page, username: string, household: string) {
  await page.goto("/register");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByLabel("Household name").fill(household);
  await page.getByLabel("Timezone (IANA)").fill("UTC");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
}

test("login persists and logout ends the session", async ({ page }) => {
  const username = `login${Date.now()}`;
  await register(page, username, "Login home");
  await page.reload();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill("a sufficiently long password");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
});

test("household merge and read-only permissions on a phone viewport", async ({ browser }) => {
  const aliceContext = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const bobContext = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const alice = await aliceContext.newPage();
  const bob = await bobContext.newPage();
  const suffix = Date.now();
  const aliceName = `alice${suffix}`;
  const bobName = `bobby${suffix}`;
  try {
    await register(alice, aliceName, "Alice home");
    await register(bob, bobName, "Bob home");
    await alice.getByRole("link", { name: "Settings" }).tap();
    await alice.getByLabel("Member username").fill(bobName);
    await alice.getByRole("button", { name: "Invite household" }).tap();
    await expect(alice.getByRole("status")).toHaveText("Invitation sent.");
    await bob.getByRole("link", { name: "Settings" }).tap();
    await bob.getByLabel("Household name after merge").selectOption("source");
    await bob.getByRole("button", { name: "Accept and merge" }).tap();
    await expect(bob.getByRole("status")).toHaveText("Households merged.");
    await bob.getByLabel(aliceName).selectOption("read-only");
    await expect(bob.getByRole("status")).toHaveText("Role updated.");
    await alice.reload();
    await expect(alice.getByText("Your role: read-only")).toBeVisible();
    await expect(alice.getByRole("button", { name: "Invite household" })).toHaveCount(0);
  } finally {
    await aliceContext.close();
    await bobContext.close();
  }
});
