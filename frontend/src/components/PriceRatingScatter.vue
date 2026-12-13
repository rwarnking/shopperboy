<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import * as d3 from "d3";

const props = defineProps<{
  unit: string;
  data: { rating: number; price: number; label: string }[];
}>();
const element = ref<SVGSVGElement | null>(null);

function draw() {
  if (!element.value) return;
  const svg = d3.select(element.value);
  svg.selectAll("*").remove();
  const rows = props.data.filter(
    (row) => Number.isFinite(row.price) && Number.isFinite(row.rating),
  );
  if (!rows.length) return;
  const x = d3.scaleLinear().domain([0, 10]).range([70, 620]);
  const y = d3
    .scaleLinear()
    .domain([0, d3.max(rows, (row) => row.price) || 1])
    .nice()
    .range([235, 15]);
  svg
    .append("g")
    .attr("transform", "translate(0,235)")
    .call(d3.axisBottom(x).ticks(10));
  svg
    .append("g")
    .attr("transform", "translate(70,0)")
    .call(d3.axisLeft(y).ticks(5));
  svg
    .selectAll("circle")
    .data(rows)
    .join("circle")
    .attr("cx", (row) => x(row.rating))
    .attr("cy", (row) => y(row.price))
    .attr("r", 5)
    .attr("fill", "#69b9a2")
    .append("title")
    .text(
      (row) =>
        `${row.label}: ${row.rating}/10, €${row.price} per ${props.unit}`,
    );
}

onMounted(draw);
watch(() => [props.data, props.unit], draw, { deep: true });
</script>

<template>
  <div>
    <h3>Purchase-time rating versus price per {{ unit }}</h3>
    <p>Horizontal: rating (0–10). Vertical: euros per {{ unit }}.</p>
    <svg
      ref="element"
      viewBox="0 0 640 270"
      role="img"
      :aria-label="`Purchase-time ratings versus euro price per ${unit}; data listed below`"
      style="width: 100%; max-width: 640px; color: currentColor"
    />
  </div>
</template>
