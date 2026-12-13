import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import TimeSeriesChart from "../src/components/TimeSeriesChart.vue";

describe("TimeSeriesChart", () => {
  it("draws new data and leaves a gap for unavailable values", async () => {
    const wrapper = mount(TimeSeriesChart, {
      props: { title: "Balance", unit: "EUR", series: ["Balance"], data: [] },
    });
    expect(wrapper.text()).toContain("No recorded data");
    await wrapper.setProps({
      data: [
        { label: "Jan", values: [5] },
        { label: "Feb", values: [null] },
        { label: "Mar", values: [7] },
      ],
    });
    expect(wrapper.findAll("circle")).toHaveLength(2);
    const path = wrapper.find('path[stroke-width="2"]').attributes("d");
    expect(path?.match(/M/g)).toHaveLength(2);
  });
});
