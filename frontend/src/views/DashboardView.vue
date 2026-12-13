<script setup lang="ts">
import { onMounted, ref } from "vue";
import {
  request,
  type DashboardSummary,
  type MoneyOverview,
} from "../services/api";

const summary = ref<DashboardSummary | null>(null);
const money = ref<MoneyOverview | null>(null);
const error = ref("");
const loading = ref(false);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [dashboard, overview] = await Promise.all([
      request<DashboardSummary>("/analysis/dashboard"),
      request<MoneyOverview>("/money/overview?period=current_month"),
    ]);
    summary.value = dashboard;
    money.value = overview;
  } catch (cause) {
    error.value =
      cause instanceof Error
        ? cause.message
        : "The dashboard could not be loaded.";
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>

<template>
  <section>
    <p class="eyebrow">Household overview</p>
    <h1>Dashboard</h1>
    <p v-if="loading">Loading dashboard…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button v-if="error" type="button" @click="load">Retry dashboard</button>
    <template v-if="summary && money">
      <p>
        Month to date: {{ summary.month_start }} to {{ summary.through }} ({{
          summary.timezone
        }}).
      </p>
      <div class="card-grid">
        <article class="card">
          <h2>Money</h2>
          <p v-if="money.period.has_data">
            Recorded expenses: €{{ money.period.expenses }}; savings: €{{
              money.period.savings
            }}.
          </p>
          <p v-else>No transactions recorded this month.</p>
          <p>
            Recorded balance:
            {{ money.balance === null ? "unavailable" : `€${money.balance}` }}.
          </p>
          <p>Balances depend on recorded openings and transactions.</p>
          <RouterLink to="/money">View money</RouterLink>
        </article>
        <article class="card">
          <h2>Shopping and stock</h2>
          <p>
            {{ summary.open_shopping_items }} open shopping items;
            {{ summary.inventory_entries }} in-stock entries.
          </p>
          <p>
            Itemized grocery spending:
            {{
              summary.grocery_spending === null
                ? "no purchases recorded"
                : `€${summary.grocery_spending}`
            }}.
          </p>
          <RouterLink to="/shopping">View shopping</RouterLink>
        </article>
        <article class="card">
          <h2>Media</h2>
          <p>
            {{
              summary.media_minutes === null
                ? "No media sessions recorded this month."
                : `${summary.media_minutes} minutes recorded this month.`
            }}
          </p>
          <RouterLink to="/media">View media</RouterLink>
        </article>
      </div>
      <div class="card-grid">
        <article class="card">
          <h2>Recent expenses</h2>
          <p v-if="!summary.recent_expenses.length">No expenses recorded.</p>
          <ul>
            <li v-for="(row, index) in summary.recent_expenses" :key="index">
              {{ row.date }} — {{ row.description }}: €{{ row.amount }}
            </li>
          </ul>
        </article>
        <article class="card">
          <h2>Recent media activity this month</h2>
          <p v-if="!summary.recent_media.length">
            No activity recorded this month.
          </p>
          <ul>
            <li v-for="(row, index) in summary.recent_media" :key="index">
              {{ row.title }} — {{ row.kind }}, {{ row.minutes }} minutes ({{
                new Date(row.started_at).toLocaleString(undefined, {
                  timeZone: row.timezone,
                })
              }}
              {{ row.timezone }})
            </li>
          </ul>
        </article>
      </div>
      <p><RouterLink to="/analysis">Explore analysis</RouterLink></p>
    </template>
  </section>
</template>
