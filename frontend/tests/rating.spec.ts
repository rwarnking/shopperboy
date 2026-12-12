import { flushPromises, mount } from "@vue/test-utils";
import { expect, it, vi } from "vitest";
import RatingPanel from "../src/components/RatingPanel.vue";

const mocks = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("../src/services/api", () => ({ request: mocks.request }));
vi.mock("../src/stores/auth", async () => ({
  currentUser: (await import("vue")).ref({
    id: 1,
    username: "alice",
    role: "read-and-write",
  }),
}));

it("waits for the existing rating before allowing edits", async () => {
  let resolveRating!: (value: object) => void;
  const pending = new Promise<object>((resolve) => {
    resolveRating = resolve;
  });
  mocks.request.mockImplementation((path: string) =>
    path === "/household"
      ? Promise.resolve({ members: [{ id: 1, username: "alice" }] })
      : pending,
  );
  const wrapper = mount(RatingPanel, { props: { kind: "item", targetId: 1 } });
  await flushPromises();
  expect(
    wrapper.get('input[type="number"]').attributes("disabled"),
  ).toBeDefined();
  resolveRating({
    history: [
      {
        value: 7,
        comment: "Existing",
        created_at: "2026-01-01T12:00:00Z",
        created_timezone: "UTC",
        modified_at: "2026-01-01T12:00:00Z",
        modified_timezone: "UTC",
      },
    ],
    next_page: null,
  });
  await flushPromises();
  expect(
    wrapper.get<HTMLInputElement>('input[type="number"]').element.value,
  ).toBe("7");
  expect(
    wrapper.get('input[type="number"]').attributes("disabled"),
  ).toBeUndefined();
  wrapper.unmount();
});

it("uses the media-specific rating endpoint", async () => {
  mocks.request.mockReset();
  mocks.request.mockImplementation((path: string) =>
    Promise.resolve(
      path === "/household"
        ? { members: [{ id: 1, username: "alice" }] }
        : { history: [], next_page: null },
    ),
  );
  const wrapper = mount(RatingPanel, { props: { kind: "media", targetId: 7 } });
  await flushPromises();
  expect(mocks.request).toHaveBeenCalledWith(
    "/media/7/ratings?user_id=1&page=1",
  );
  await wrapper.get('input[type="number"]').setValue("8");
  await wrapper.get("form").trigger("submit");
  await flushPromises();
  expect(mocks.request).toHaveBeenCalledWith("/media/7/ratings", "POST", {
    value: 8,
    comment: "",
  });
  wrapper.unmount();
});
