<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import * as d3 from "d3";

const props = defineProps<{
  title: string;
  unit: string;
  series: string[];
  data: { label: string; values: (number | null)[] }[];
}>();
const element = ref<SVGSVGElement | null>(null);
const colors = ["#69b9a2", "#f0a36b", "#9aa9ff", "#e7ca66"];

function draw() {
  if (!element.value) return;
  const svg = d3.select(element.value);
  svg.selectAll("*").remove();
  const values = props.data
    .flatMap((row) => row.values)
    .filter(
      (value): value is number => value !== null && Number.isFinite(value),
    );
  if (!props.data.length || !values.length) return;
  const width = 640,
    height = 300,
    left = 70,
    right = 20,
    top = 15,
    bottom = 70;
  const x = d3
    .scalePoint<string>()
    .domain(props.data.map((_, index) => String(index)))
    .range([left, width - right]);
  const low = Math.min(0, d3.min(values) ?? 0),
    high = Math.max(0, d3.max(values) ?? 0);
  const y = d3
    .scaleLinear()
    .domain(low === high ? [0, 1] : [low, high])
    .nice()
    .range([height - bottom, top]);
  const step = Math.max(1, Math.ceil(props.data.length / 8));
  svg
    .append("g")
    .attr("transform", `translate(0,${height - bottom})`)
    .call(
      d3
        .axisBottom(x)
        .tickValues(x.domain().filter((_, index) => index % step === 0))
        .tickFormat((index) => props.data[Number(index)]?.label ?? ""),
    )
    .selectAll("text")
    .attr("transform", "rotate(-25)")
    .style("text-anchor", "end");
  svg
    .append("g")
    .attr("transform", `translate(${left},0)`)
    .call(d3.axisLeft(y).ticks(5));
  props.series.forEach((name, seriesIndex) => {
    const line = d3
      .line<(typeof props.data)[number]>()
      .defined(
        (row) =>
          row.values[seriesIndex] != null &&
          Number.isFinite(row.values[seriesIndex]),
      )
      .x((_, index) => x(String(index)) ?? left)
      .y((row) => y(row.values[seriesIndex] ?? 0));
    svg
      .append("path")
      .datum(props.data)
      .attr("fill", "none")
      .attr("stroke", colors[seriesIndex % colors.length] ?? "#69b9a2")
      .attr("stroke-width", 2)
      .attr("d", line);
    svg
      .append("g")
      .selectAll("circle")
      .data(
        props.data
          .map((row, index) => ({ row, index }))
          .filter(
            ({ row }) =>
              row.values[seriesIndex] != null &&
              Number.isFinite(row.values[seriesIndex]),
          ),
      )
      .join("circle")
      .attr("cx", ({ index }) => x(String(index)) ?? left)
      .attr("cy", ({ row }) => y(row.values[seriesIndex] ?? 0))
      .attr("r", 3)
      .attr("fill", colors[seriesIndex % colors.length] ?? "#69b9a2")
      .append("title")
      .text(
        ({ row }) =>
          `${row.label}: ${name} ${row.values[seriesIndex]} ${props.unit}`,
      );
  });
}

onMounted(draw);
watch(() => [props.data, props.series, props.unit], draw, {
  deep: true,
  flush: "post",
});
</script>

<template>
  <div>
    <h3>{{ title }}</h3>
    <p
      v-if="
        !data.length ||
        !data.some((row) => row.values.some((value) => value !== null))
      "
    >
      No recorded data for this period.
    </p>
    <template v-else>
      <p>
        <span
          v-for="(name, index) in series"
          :key="name"
          :style="{ color: colors[index % colors.length] }"
        >
          {{ name }}<span v-if="index < series.length - 1"> · </span>
        </span>
      </p>
      <svg
        ref="element"
        viewBox="0 0 640 300"
        role="img"
        :aria-label="`${title} (${unit}); exact values appear in the table`"
        style="width: 100%; max-width: 640px; color: currentColor"
      />
    </template>
  </div>
</template>
