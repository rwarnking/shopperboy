<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import * as d3 from "d3";

const props = defineProps<{
  title: string;
  unit: string;
  data: { label: string; value: number }[];
}>();
const element = ref<SVGSVGElement | null>(null);

function draw() {
  if (!element.value) return;
  const svg = d3.select(element.value);
  svg.selectAll("*").remove();
  const rows = props.data.filter((row) => Number.isFinite(row.value));
  if (!rows.length) return;
  const width = 640,
    height = 300,
    left = 70,
    right = 20,
    top = 15,
    bottom = 85;
  const x = d3
    .scaleBand()
    .domain(rows.map((_, index) => String(index)))
    .range([left, width - right])
    .padding(0.2);
  const extent = d3.extent(rows, (row) => row.value);
  const low = Math.min(0, extent[0] ?? 0);
  const high = Math.max(0, extent[1] ?? 0);
  const y = d3
    .scaleLinear()
    .domain(low === high ? [0, 1] : [low, high])
    .nice()
    .range([height - bottom, top]);
  svg
    .append("g")
    .attr("transform", `translate(0,${height - bottom})`)
    .call(
      d3.axisBottom(x).tickFormat((index) => rows[Number(index)]?.label ?? ""),
    )
    .selectAll("text")
    .attr("transform", "rotate(-30)")
    .style("text-anchor", "end");
  svg
    .append("g")
    .attr("transform", `translate(${left},0)`)
    .call(d3.axisLeft(y).ticks(5));
  svg
    .append("line")
    .attr("x1", left)
    .attr("x2", width - right)
    .attr("y1", y(0))
    .attr("y2", y(0))
    .attr("stroke", "currentColor");
  svg
    .selectAll("rect")
    .data(rows)
    .join("rect")
    .attr("x", (_, index) => x(String(index)) ?? left)
    .attr("width", x.bandwidth())
    .attr("y", (row) => y(Math.max(0, row.value)))
    .attr("height", (row) => Math.abs(y(row.value) - y(0)))
    .attr("fill", "#69b9a2")
    .append("title")
    .text((row) => `${row.label}: ${row.value} ${props.unit}`);
}

onMounted(draw);
watch(() => [props.data, props.unit], draw, { deep: true });
</script>

<template>
  <div>
    <h3>{{ title }}</h3>
    <p v-if="!data.length">No recorded data for this period.</p>
    <svg
      v-show="data.length"
      ref="element"
      viewBox="0 0 640 300"
      role="img"
      :aria-label="`${title} (${unit}); exact values appear in the table`"
      style="width: 100%; max-width: 640px; color: currentColor"
    />
  </div>
</template>
