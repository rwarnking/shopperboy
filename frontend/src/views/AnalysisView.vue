<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import BarChart from "../components/BarChart.vue";
import PriceRatingAnalysis from "../components/PriceRatingAnalysis.vue";
import ProductPrices from "../components/ProductPrices.vue";
import TimeSeriesChart from "../components/TimeSeriesChart.vue";
import {
  request,
  type AnalysisOverview,
  type AnalysisProduct,
  type AnalysisRecipe,
  type Category,
  type MoneyOverview,
  type User,
} from "../services/api";
import { currentUser } from "../stores/auth";

function localDate(): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: currentUser.value?.timezone ?? "UTC",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const part = (name: string) =>
    parts.find((value) => value.type === name)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

const today = localDate();
const start = ref(`${today.slice(0, 4)}-01-01`);
const end = ref(today);
const userId = ref(currentUser.value?.id ?? 0);
const categoryId = ref<number | null>(null);
const minimum = ref(1);
const members = ref<User[]>([]);
const categories = ref<Category[]>([]);
const categoryNext = ref<number | null>(null);
const overview = ref<AnalysisOverview | null>(null);
const money = ref<MoneyOverview | null>(null);
const products = ref<AnalysisProduct[]>([]);
const productNext = ref<number | null>(null);
const recipes = ref<AnalysisRecipe[]>([]);
const recipeNext = ref<number | null>(null);
const priceProduct = ref<AnalysisProduct | null>(null);
const applied = ref("");
const error = ref("");
const loading = ref(false);
const filtersReady = ref(false);

const moneySeries = computed(() =>
  (money.value?.series ?? []).map((point) => ({
    label: point.start.slice(0, 7),
    values: [
      point.has_data ? Number(point.income) : null,
      point.has_data ? Number(point.expenses) : null,
      point.has_data ? Number(point.savings) : null,
      point.balance === null ? null : Number(point.balance),
    ],
  })),
);
function financeBars(kind: string) {
  return (overview.value?.finance_categories ?? [])
    .filter((row) => row.kind === kind)
    .map((row) => ({ label: row.category, value: Number(row.amount) }));
}
async function loadCategories(page = 1) {
  const result = await request<{
    categories: Category[];
    next_page: number | null;
  }>(`/catalog/categories?include_retired=1&page=${page}`);
  categories.value =
    page === 1
      ? result.categories
      : [...categories.value, ...result.categories];
  categoryNext.value = result.next_page;
}
async function run(action: () => Promise<void>) {
  error.value = "";
  loading.value = true;
  try {
    await action();
  } catch (cause) {
    error.value =
      cause instanceof Error
        ? cause.message
        : "The analysis could not be loaded.";
  } finally {
    loading.value = false;
  }
}
async function apply() {
  await run(async () => {
    const params = new URLSearchParams({
      start: start.value,
      end: end.value,
      user_id: String(userId.value),
      minimum_count: String(minimum.value),
    });
    if (categoryId.value !== null)
      params.set("category_id", String(categoryId.value));
    const moneyParams = new URLSearchParams({
      period: "custom",
      start: start.value,
      end: end.value,
    });
    const [summary, financial, productRows, recipeRows] = await Promise.all([
      request<AnalysisOverview>(`/analysis/overview?${params}`),
      request<MoneyOverview>(`/money/overview?${moneyParams}`),
      request<{ products: AnalysisProduct[]; next_page: number | null }>(
        `/analysis/products?${params}`,
      ),
      request<{ recipes: AnalysisRecipe[]; next_page: number | null }>(
        `/analysis/recipes?${params}`,
      ),
    ]);
    applied.value = params.toString();
    overview.value = summary;
    money.value = financial;
    products.value = productRows.products;
    productNext.value = productRows.next_page;
    recipes.value = recipeRows.recipes;
    recipeNext.value = recipeRows.next_page;
    priceProduct.value = null;
  });
}
async function moreProducts(page: number) {
  await run(async () => {
    const params = new URLSearchParams(applied.value);
    params.set("page", String(page));
    const result = await request<{
      products: AnalysisProduct[];
      next_page: number | null;
    }>(`/analysis/products?${params}`);
    products.value.push(...result.products);
    productNext.value = result.next_page;
  });
}
async function moreRecipes(page: number) {
  await run(async () => {
    const params = new URLSearchParams(applied.value);
    params.set("page", String(page));
    const result = await request<{
      recipes: AnalysisRecipe[];
      next_page: number | null;
    }>(`/analysis/recipes?${params}`);
    recipes.value.push(...result.recipes);
    recipeNext.value = result.next_page;
  });
}
async function initialize() {
  await run(async () => {
    const household = await request<{ members: User[] }>("/household");
    members.value = household.members;
    await loadCategories();
    filtersReady.value = true;
  });
  if (!error.value) await apply();
}
onMounted(initialize);
</script>

<template>
  <section>
    <h1>Analysis</h1>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button v-if="error && !filtersReady" type="button" @click="initialize">
      Retry loading filters
    </button>
    <form class="form card" @submit.prevent="apply">
      <h2>Filters</h2>
      <fieldset :disabled="loading || !filtersReady" class="money-fields">
        <label>From <input v-model="start" type="date" required /></label>
        <label>To <input v-model="end" type="date" required /></label>
        <label
          >Rating owner
          <select v-model.number="userId">
            <option
              v-for="member in members"
              :key="member.id"
              :value="member.id"
            >
              {{ member.username }}
            </option>
          </select>
        </label>
        <label
          >Grocery category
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
          @click="run(() => loadCategories(categoryNext ?? 1))"
        >
          More categories
        </button>
        <label
          >Minimum product purchase count
          <input v-model.number="minimum" type="number" min="1" required
        /></label>
        <button type="submit">Apply filters</button>
      </fieldset>
    </form>
    <p v-if="loading">Loading analysis…</p>
    <template v-if="overview && money">
      <p>
        Applied: {{ overview.filters.start }} to {{ overview.filters.end }};
        ratings for
        {{
          members.find((member) => member.id === overview?.filters.user_id)
            ?.username ?? `user #${overview.filters.user_id}`
        }}; grocery category
        {{
          categories.find(
            (category) => category.id === overview?.filters.category_id,
          )?.name ?? "all"
        }}; minimum {{ overview.filters.minimum_count }} purchases.
      </p>
      <p>
        Transaction and purchase dates use their recorded dates. Consumption,
        cooking and media sessions use {{ overview.filters.timezone }}. Grocery
        category applies only to purchases; minimum count applies only to
        products. Ratings are current, not date-filtered. Charts are
        approximate; exact recorded amounts appear below.
      </p>

      <article class="card">
        <h2>Financial overview</h2>
        <p>
          Totals include recorded transactions only and exclude transfers from
          income, expenses and savings. Balance depends on recorded opening
          balances and transactions; unavailable values are not plotted as zero.
        </p>
        <TimeSeriesChart
          title="Money over time"
          unit="EUR"
          :series="['Income', 'Expenses', 'Savings', 'Balance']"
          :data="moneySeries"
        />
        <div style="overflow-x: auto">
          <table>
            <thead>
              <tr>
                <th>Period</th>
                <th>Income</th>
                <th>Expenses</th>
                <th>Savings</th>
                <th>Balance</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="period in money.series" :key="period.start">
                <td>{{ period.start }}–{{ period.end }}</td>
                <td>{{ period.has_data ? `€${period.income}` : "No data" }}</td>
                <td>
                  {{ period.has_data ? `€${period.expenses}` : "No data" }}
                </td>
                <td>
                  {{ period.has_data ? `€${period.savings}` : "No data" }}
                </td>
                <td>
                  {{
                    period.balance === null
                      ? "Unavailable"
                      : `€${period.balance}`
                  }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <BarChart
          title="Income by category"
          unit="EUR"
          :data="financeBars('income')"
        />
        <BarChart
          title="Expenses by category"
          unit="EUR"
          :data="financeBars('expense')"
        />
        <ul>
          <li
            v-for="row in overview.finance_categories"
            :key="`${row.kind}-${row.category}`"
          >
            {{ row.kind }} — {{ row.category }}: €{{ row.amount }} ({{
              row.count
            }}
            transactions)
          </li>
        </ul>
      </article>

      <article class="card">
        <h2>Grocery purchases and consumption</h2>
        <p>
          Spending covers recorded purchase lines, not unitemized expenses.
          Frequency counts purchase lines.
        </p>
        <BarChart
          title="Itemized grocery spending by month"
          unit="EUR"
          :data="
            overview.grocery_months.map((row) => ({
              label: row.month,
              value: Number(row.amount),
            }))
          "
        />
        <BarChart
          title="Purchase frequency by month"
          unit="purchase lines"
          :data="
            overview.grocery_months.map((row) => ({
              label: row.month,
              value: row.count,
            }))
          "
        />
        <ul>
          <li v-for="row in overview.grocery_months" :key="row.month">
            {{ row.month }}: €{{ row.amount }}, {{ row.count }} purchase lines
          </li>
        </ul>
        <BarChart
          title="Grocery spending by category"
          unit="EUR"
          :data="
            overview.grocery_categories.map((row) => ({
              label: row.category,
              value: Number(row.amount),
            }))
          "
        />
        <ul>
          <li
            v-for="row in overview.grocery_categories"
            :key="row.category_id ?? 'unknown'"
          >
            {{ row.category }}: €{{ row.amount }}, {{ row.count }} purchase
            lines
          </li>
        </ul>
        <h3>Recorded consumption</h3>
        <p>
          Totals include consumption events only; weights use g, volumes use ml,
          and count and package remain separate. Category filter does not apply.
        </p>
        <p v-if="!overview.consumption.length">No consumption recorded.</p>
        <ul>
          <li v-for="row in overview.consumption" :key="row.unit">
            {{ row.quantity }} {{ row.unit }}
          </li>
        </ul>
      </article>

      <article class="card">
        <h2>Products: spending and ratings</h2>
        <p>
          Totals and counts use filtered purchase lines. Ratings are the
          selected member's current ratings; missing ratings are unavailable.
        </p>
        <p v-if="!products.length">No products match these filters.</p>
        <div style="overflow-x: auto">
          <table v-if="products.length">
            <thead>
              <tr>
                <th>Product</th>
                <th>Purchases</th>
                <th>Spent</th>
                <th>Current rating</th>
                <th>Prices</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="product in products" :key="product.id">
                <td>{{ product.name }}</td>
                <td>{{ product.purchase_count }}</td>
                <td>€{{ product.total_spent }}</td>
                <td>
                  {{
                    product.current_rating === null
                      ? "Unavailable"
                      : `${product.current_rating}/10`
                  }}
                </td>
                <td>
                  <button type="button" @click="priceProduct = product">
                    View price history
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <button
          v-if="productNext"
          type="button"
          :disabled="loading"
          @click="moreProducts(productNext ?? 1)"
        >
          More products
        </button>
        <section v-if="priceProduct">
          <h3>{{ priceProduct.name }} — all recorded household purchases</h3>
          <p>
            Price history below is not restricted to the analysis date or
            category filters.
          </p>
          <ProductPrices :key="priceProduct.id" :product-id="priceProduct.id" />
        </section>
      </article>

      <article class="card">
        <h2>Recipes</h2>
        <p>
          Cooking counts use the original cooking snapshot, including archived
          meals. Ratings are current. Known costs allocate recorded purchase
          totals proportionally to consumed stock. A cooking is excluded from
          cost when any ingredient lacks reliable, unchanged purchase
          provenance. Known costs are totals for the indicated subset, not
          estimates of missing costs.
        </p>
        <p v-if="!recipes.length">
          No recorded cooking or ratings for this member.
        </p>
        <div style="overflow-x: auto">
          <table v-if="recipes.length">
            <thead>
              <tr>
                <th>Recipe</th>
                <th>Cookings</th>
                <th>Costed cookings</th>
                <th>Known cost</th>
                <th>Current rating</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="recipe in recipes" :key="recipe.id">
                <td>{{ recipe.name }}</td>
                <td>{{ recipe.cooked_count }}</td>
                <td>{{ recipe.known_cost_count }}</td>
                <td>
                  {{
                    recipe.known_cost === null
                      ? "Unavailable"
                      : `€${recipe.known_cost}`
                  }}
                </td>
                <td>
                  {{
                    recipe.current_rating === null
                      ? "Unavailable"
                      : `${recipe.current_rating}/10`
                  }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <button
          v-if="recipeNext"
          type="button"
          :disabled="loading"
          @click="moreRecipes(recipeNext ?? 1)"
        >
          More recipes
        </button>
      </article>

      <article class="card">
        <h2>Media</h2>
        <p>
          Recorded session minutes include rewatches. The rating distribution is
          the selected member's current ratings, regardless of session dates.
        </p>
        <BarChart
          title="Media time by type"
          unit="minutes"
          :data="
            overview.media_activity.map((row) => ({
              label: row.kind,
              value: row.minutes,
            }))
          "
        />
        <ul>
          <li v-for="row in overview.media_activity" :key="row.kind">
            {{ row.kind }}: {{ row.minutes }} minutes across
            {{ row.sessions }} sessions
          </li>
        </ul>
        <BarChart
          title="Current media rating distribution"
          unit="ratings"
          :data="
            overview.media_ratings.map((row) => ({
              label: String(row.rating),
              value: row.count,
            }))
          "
        />
        <ul>
          <li v-for="row in overview.media_ratings" :key="row.rating">
            {{ row.rating }}/10: {{ row.count }} ratings
          </li>
        </ul>
      </article>
    </template>
    <PriceRatingAnalysis />
  </section>
</template>
