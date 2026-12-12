import { mount, flushPromises } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AuthView from "../src/views/AuthView.vue";

const mocks = vi.hoisted(() => ({ signIn: vi.fn(), push: vi.fn() }));
vi.mock("vue-router", () => ({
  useRoute: () => ({ name: "register" }),
  useRouter: () => ({ push: mocks.push }),
}));
vi.mock("../src/stores/auth", async () => ({
  signIn: mocks.signIn,
  authError: (await import("vue")).ref(""),
}));

describe("registration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("submits a new household and timezone", async () => {
    mocks.signIn.mockResolvedValue(undefined);
    const wrapper = mount(AuthView, { global: { stubs: ["RouterLink"] } });
    const inputs = wrapper.findAll("input");
    await inputs[0].setValue("alice");
    await inputs[1].setValue("a sufficiently long password");
    await inputs[2].setValue("Home");
    await inputs[3].setValue("Europe/Berlin");
    await wrapper.find("form").trigger("submit");
    await flushPromises();
    expect(mocks.signIn).toHaveBeenCalledWith("register", {
      username: "alice",
      password: "a sufficiently long password",
      household_name: "Home",
      timezone: "Europe/Berlin",
    });
    expect(mocks.push).toHaveBeenCalledWith("/");
  });

  it("shows a registration error", async () => {
    mocks.signIn.mockRejectedValue(new Error("Username is already in use."));
    const wrapper = mount(AuthView, { global: { stubs: ["RouterLink"] } });
    await wrapper.find("form").trigger("submit");
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toBe("Username is already in use.");
  });
});
