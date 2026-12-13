import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import DashboardView from "../src/views/DashboardView.vue";

describe("DashboardView", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows missing balance and activity as unavailable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => ({
        ok: true,
        json: async () =>
          url.includes("/analysis/dashboard")
            ? {
                month_start: "2026-03-01",
                through: "2026-03-10",
                timezone: "UTC",
                open_shopping_items: 0,
                inventory_entries: 0,
                grocery_spending: null,
                media_minutes: null,
                recent_expenses: [],
                recent_media: [],
              }
            : { period: { has_data: false }, balance: null },
      })),
    );
    const wrapper = mount(DashboardView, { global: { stubs: ["RouterLink"] } });
    await flushPromises();
    expect(wrapper.find("h1").text()).toBe("Dashboard");
    expect(wrapper.text()).toContain("Recorded balance: unavailable");
    expect(wrapper.text()).toContain("no purchases recorded");
    expect(wrapper.text()).toContain("No media sessions recorded");
  });
});
