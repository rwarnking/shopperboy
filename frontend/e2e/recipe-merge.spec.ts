import { expect, test, type APIRequestContext } from "@playwright/test";

test("household merge lets the recipient choose conflicting meals", async ({
  browser,
  baseURL,
}) => {
  const source = await browser.newContext({ baseURL });
  const target = await browser.newContext({ baseURL });
  async function post(api: APIRequestContext, path: string, data: object) {
    const csrf = await (await api.get("/api/v1/auth/csrf")).json();
    const response = await api.post(`/api/v1${path}`, {
      data,
      headers: { "X-CSRF-Token": csrf.csrf_token },
    });
    expect(response.ok()).toBeTruthy();
    return response.json();
  }
  const suffix = Date.now();
  for (const [context, username] of [
    [source, `source${suffix}`],
    [target, `target${suffix}`],
  ] as const) {
    await post(context.request, "/auth/register", {
      username,
      password: "a sufficiently long password",
      household_name: username,
      timezone: "UTC",
    });
  }
  for (const [context, name] of [
    [source, "Source meal"],
    [target, "Target meal"],
  ] as const) {
    const result = await post(context.request, "/recipes", {
      name,
      instructions: "Mix",
      servings: 2,
      preparation_minutes: 5,
      ingredients: [{ item_id: 1, quantity: "1", unit: "count" }],
    });
    await post(context.request, "/recipes/meals", {
      recipe_id: result.recipe.id,
      date: "2026-03-01",
      people: 2,
    });
  }
  await post(source.request, "/household/invitations", {
    username: `target${suffix}`,
  });
  const page = await target.newPage();
  await page.goto("/settings");
  await page
    .getByRole("combobox", { name: "Household name after merge" })
    .selectOption("source");
  await page
    .getByRole("combobox", { name: "Meal on 2026-03-01" })
    .selectOption("source");
  await page.getByRole("button", { name: "Accept and merge" }).click();
  await expect(page.getByRole("status")).toContainText("Households merged");
  await page.goto("/recipes");
  await expect(
    page.getByRole("row", { name: /Source meal.*Planned/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("row", { name: /Target meal.*Archived/ }),
  ).toBeVisible();
  await source.close();
  await target.close();
});
