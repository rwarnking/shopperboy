<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import TimeSeriesChart from "./TimeSeriesChart.vue";
import { request, type PriceSummary, type Purchase } from "../services/api";

const props = defineProps<{ productId: number }>();
const purchases = ref<Purchase[]>([]);
const summaries = ref<PriceSummary[]>([]);
const totalSpent = ref("0.00");
const latest = ref<Purchase | null>(null);
const nextPage = ref<number | null>(null);
const error = ref("");
const busy = ref(false);
const priceSeries = computed(() => {
  const groups = new Map<string, Purchase[]>();
  for (const purchase of purchases.value) {
    if (purchase.unit_price === null) continue;
    const rows = groups.get(purchase.unit) ?? [];
    rows.push(purchase);
    groups.set(purchase.unit, rows);
  }
  return [...groups].map(([unit, rows]) => ({
    unit,
    data: rows
      .sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id)
      .map((row) => ({
        label: `${row.date} #${row.id}`,
        values: [Number(row.unit_price)],
      })),
  }));
});

async function load(page = 1) {
  busy.value = true;
  error.value = "";
  try {
    const result = await request<{
      purchases: Purchase[];
      summaries: PriceSummary[];
      total_spent: string;
      latest_recorded: Purchase | null;
      next_page: number | null;
    }>(`/shopping/products/${props.productId}/prices?page=${page}`);
    purchases.value =
      page === 1 ? result.purchases : [...purchases.value, ...result.purchases];
    summaries.value = result.summaries;
    totalSpent.value = result.total_spent;
    latest.value = result.latest_recorded;
    nextPage.value = result.next_page;
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "The request failed.";
  } finally {
    busy.value = false;
  }
}

onMounted(() => load());
</script>

<template>
  <section>
    <h3>Household purchase prices</h3>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="!summaries.length">No recorded purchases for this product.</p>
    <p v-else>Total spent: €{{ totalSpent }}.</p>
    <p v-if="latest">
      Latest recorded purchase: {{ latest.date }}, total €{{ latest.total }};
      unit price
      {{
        latest.unit_price === null
          ? "unknown"
          : `€${latest.unit_price} per ${latest.unit}`
      }}.
    </p>
    <p v-for="group in summaries" :key="group.unit">
      Per {{ group.unit }}: {{ group.purchase_count }} purchase(s), total spent
      €{{ group.total_spent }}; unit prices from
      {{ group.priced_count }} record(s): minimum
      {{ group.minimum === null ? "unknown" : `€${group.minimum}` }}, maximum
      {{ group.maximum === null ? "unknown" : `€${group.maximum}` }}, average
      {{ group.average === null ? "unknown" : `€${group.average}` }}.
    </p>
    <h4>Purchase history</h4>
    <p v-if="priceSeries.length">
      Price charts show loaded purchases with known unit prices, separated by
      unit. Same-day points are ordered by purchase ID, not necessarily purchase
      time.
    </p>
    <TimeSeriesChart
      v-for="group in priceSeries"
      :key="group.unit"
      :title="`Unit-price history per ${group.unit}`"
      unit="EUR"
      :series="['Unit price']"
      :data="group.data"
    />
    <p v-for="purchase in purchases" :key="purchase.id">
      {{ purchase.date }} {{ purchase.time ?? "(time unknown)" }} ({{
        purchase.timezone
      }}): {{ purchase.quantity }} {{ purchase.unit }}, paid €{{
        purchase.total
      }}, unit price
      {{
        purchase.unit_price === null ? "unknown" : `€${purchase.unit_price}`
      }}.
    </p>
    <button
      v-if="nextPage"
      type="button"
      :disabled="busy"
      @click="load(nextPage ?? 1)"
    >
      More prices
    </button>
  </section>
</template>
