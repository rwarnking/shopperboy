<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import PriceRatingScatter from "./PriceRatingScatter.vue";
import {
  request,
  type Category,
  type Purchase,
  type User,
} from "../services/api";
import { currentUser } from "../stores/auth";

type Observation = Purchase & { product: string; rating: number };
const users = ref<User[]>([]);
const categories = ref<Category[]>([]);
const categoryNext = ref<number | null>(null);
const userId = ref<number | null>(currentUser.value?.id ?? null);
const categoryId = ref<number | null>(null);
const start = ref("");
const end = ref("");
const minimum = ref(1);
const observations = ref<Observation[]>([]);
const nextPage = ref<number | null>(null);
const error = ref("");
const busy = ref(false);
const applied = ref("");
const appliedParams = ref("");
const scatterGroups = computed(() => {
  const groups = new Map<
    string,
    { rating: number; price: number; label: string }[]
  >();
  for (const point of observations.value) {
    if (point.unit_price === null) continue;
    const price = Number(point.unit_price);
    if (!Number.isFinite(price)) continue;
    const values = groups.get(point.unit) ?? [];
    values.push({
      rating: point.rating,
      price,
      label: `${point.date}: ${point.product}`,
    });
    groups.set(point.unit, values);
  }
  return [...groups].map(([unit, data]) => ({ unit, data }));
});

async function loadCategories(page = 1) {
  busy.value = true;
  error.value = "";
  try {
    const result = await request<{
      categories: Category[];
      next_page: number | null;
    }>(`/catalog/categories?include_retired=1&page=${page}`);
    categories.value =
      page === 1
        ? result.categories
        : [...categories.value, ...result.categories];
    categoryNext.value = result.next_page;
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "The request failed.";
  } finally {
    busy.value = false;
  }
}

async function load(page = 1) {
  busy.value = true;
  error.value = "";
  try {
    const params =
      page === 1
        ? new URLSearchParams({
            user_id: String(userId.value),
            minimum_count: String(minimum.value),
          })
        : new URLSearchParams(appliedParams.value);
    if (page === 1) {
      if (categoryId.value !== null)
        params.set("category_id", String(categoryId.value));
      if (start.value) params.set("start", start.value);
      if (end.value) params.set("end", end.value);
    }
    params.set("page", String(page));
    const result = await request<{
      observations: Observation[];
      next_page: number | null;
    }>(`/shopping/price-rating?${params}`);
    observations.value =
      page === 1
        ? result.observations
        : [...observations.value, ...result.observations];
    nextPage.value = result.next_page;
    if (page === 1) {
      params.delete("page");
      appliedParams.value = params.toString();
      applied.value = `User #${userId.value}; category ${categoryId.value ?? "all"}; ${start.value || "earliest"} to ${end.value || "latest"}; minimum ${minimum.value} purchases.`;
    }
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "The request failed.";
  } finally {
    busy.value = false;
  }
}

onMounted(async () => {
  try {
    const [household, catalog] = await Promise.all([
      request<{ members: User[] }>("/household"),
      request<{ categories: Category[]; next_page: number | null }>(
        "/catalog/categories?include_retired=1",
      ),
    ]);
    users.value = household.members;
    categories.value = catalog.categories;
    categoryNext.value = catalog.next_page;
    await load();
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "The request failed.";
  }
});
</script>

<template>
  <article class="card">
    <h2>Purchase price and rating</h2>
    <p>
      Only purchases with a known unit price and a determinable rating at
      purchase time are shown. Units are not converted. These filters and the
      loaded observations are independent of the other analysis sections.
    </p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <form class="form" @submit.prevent="load()">
      <fieldset class="money-fields" :disabled="busy">
        <label
          >Household member
          <select v-model.number="userId">
            <option v-for="user in users" :key="user.id" :value="user.id">
              {{ user.username }}
            </option>
          </select>
        </label>
        <label
          >Analysis category
          <select v-model.number="categoryId">
            <option :value="null">All categories</option>
            <option
              v-for="category in categories"
              :key="category.id"
              :value="category.id"
            >
              {{ category.name }}
            </option>
          </select>
        </label>
        <button
          v-if="categoryNext"
          type="button"
          @click="loadCategories(categoryNext ?? 1)"
        >
          More analysis categories
        </button>
        <label>From <input v-model="start" type="date" /></label>
        <label>To <input v-model="end" type="date" /></label>
        <label
          >Minimum purchase count
          <input v-model.number="minimum" type="number" min="1" required
        /></label>
        <button type="submit">Show analysis</button>
      </fieldset>
    </form>
    <p>{{ applied }}</p>
    <p v-if="scatterGroups.length">
      Charts show the loaded observations only, separated by recorded unit.
    </p>
    <PriceRatingScatter
      v-for="group in scatterGroups"
      :key="group.unit"
      :unit="group.unit"
      :data="group.data"
    />
    <p v-if="!observations.length">
      No complete observations for these filters.
    </p>
    <p v-for="point in observations" :key="point.id">
      {{ point.date }}: {{ point.product }}, €{{ point.unit_price }} per
      {{ point.unit }}, rating {{ point.rating }}/10.
    </p>
    <button
      v-if="nextPage"
      type="button"
      :disabled="busy"
      @click="load(nextPage ?? 1)"
    >
      More observations
    </button>
  </article>
</template>
