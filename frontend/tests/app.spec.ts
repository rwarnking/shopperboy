import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import DashboardView from "../src/views/DashboardView.vue";

describe("DashboardView", () => {
  it("shows the dashboard heading", () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ name: "Shopperboy", version: "0.1.0", api: "v1" }),
    }));
    const wrapper = mount(DashboardView);
    expect(wrapper.find("h1").text()).toBe("Dashboard");
  });
});
