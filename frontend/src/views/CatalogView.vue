<script setup lang="ts">
import { onMounted, ref } from "vue";
import RatingPanel from "../components/RatingPanel.vue";
import ProductPrices from "../components/ProductPrices.vue";
import RelatedRecipes from "../components/RelatedRecipes.vue";
import {
  request,
  type Category,
  type GroceryItem,
  type Product,
  type Proposal,
} from "../services/api";
import { currentUser } from "../stores/auth";

const categories = ref<Category[]>([]);
const categoryNext = ref<number | null>(null);
const items = ref<GroceryItem[]>([]);
const itemNext = ref<number | null>(null);
const products = ref<Product[]>([]);
const productNext = ref<number | null>(null);
const proposals = ref<Proposal[]>([]);
const proposalNext = ref<number | null>(null);
const selectedItem = ref<GroceryItem | null>(null);
const selectedProduct = ref<Product | null>(null);
const search = ref("");
const categoryFilter = ref("");
const proposalScope = ref("mine");
const formKind = ref<"item" | "product">("item");
const formOperation = ref<"create" | "update">("create");
const name = ref("");
const categoryId = ref<number | null>(null);
const productItemId = ref<number | null>(null);
const brand = ref("");
const variant = ref("");
const packageInfo = ref("");
const newCategory = ref("");
const categoryNames = ref<Record<number, string>>({});
const mergeTargets = ref<Record<number, number>>({});
const resolutions = ref<Record<number, number>>({});
const error = ref("");
const message = ref("");
const busy = ref(false);

async function perform(action: () => Promise<void>, success = "") {
  error.value = "";
  message.value = "";
  busy.value = true;
  try {
    await action();
    message.value = success;
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "The request failed.";
  } finally {
    busy.value = false;
  }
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
  for (const category of result.categories)
    categoryNames.value[category.id] = category.name;
}

async function loadItems(page = 1) {
  const params = new URLSearchParams({ page: String(page), q: search.value });
  if (categoryFilter.value) params.set("category_id", categoryFilter.value);
  const result = await request<{
    items: GroceryItem[];
    next_page: number | null;
  }>(`/catalog/items?${params}`);
  items.value = page === 1 ? result.items : [...items.value, ...result.items];
  itemNext.value = result.next_page;
}

async function loadProducts(page = 1) {
  if (!selectedItem.value) return;
  const result = await request<{
    products: Product[];
    next_page: number | null;
  }>(`/catalog/products?item_id=${selectedItem.value.id}&page=${page}`);
  products.value =
    page === 1 ? result.products : [...products.value, ...result.products];
  productNext.value = result.next_page;
}

async function loadProposals(page = 1) {
  const result = await request<{
    proposals: Proposal[];
    next_page: number | null;
  }>(`/catalog/proposals?scope=${proposalScope.value}&page=${page}`);
  proposals.value =
    page === 1 ? result.proposals : [...proposals.value, ...result.proposals];
  proposalNext.value = result.next_page;
}

onMounted(() =>
  perform(async () => {
    await Promise.all([loadCategories(), loadItems(), loadProposals()]);
  }),
);

async function selectItem(item: GroceryItem) {
  selectedItem.value = item;
  selectedProduct.value = null;
  prepare("item", "create");
  await perform(() => loadProducts());
}

function selectProduct(product: Product) {
  selectedProduct.value = product;
  prepare("product", "create");
}

function prepare(kind: "item" | "product", operation: "create" | "update") {
  formKind.value = kind;
  formOperation.value = operation;
  name.value =
    operation === "update"
      ? ((kind === "item"
          ? selectedItem.value?.name
          : selectedProduct.value?.name) ?? "")
      : "";
  categoryId.value = selectedItem.value?.category.id ?? null;
  productItemId.value = selectedItem.value?.id ?? null;
  brand.value =
    operation === "update" ? (selectedProduct.value?.brand ?? "") : "";
  variant.value =
    operation === "update" ? (selectedProduct.value?.variant ?? "") : "";
  packageInfo.value =
    operation === "update" ? (selectedProduct.value?.package_info ?? "") : "";
}

async function submitProposal() {
  await perform(async () => {
    const data =
      formKind.value === "item"
        ? { name: name.value, category_id: categoryId.value }
        : {
            name: name.value,
            item_id: productItemId.value,
            brand: brand.value,
            variant: variant.value,
            package_info: packageInfo.value,
          };
    const targetId =
      formKind.value === "item"
        ? selectedItem.value?.id
        : selectedProduct.value?.id;
    await request("/catalog/proposals", "POST", {
      kind: formKind.value,
      operation: formOperation.value,
      data,
      ...(formOperation.value === "update" ? { target_id: targetId } : {}),
    });
    name.value = "";
    await loadProposals();
  }, "Proposal submitted for review.");
}

async function review(
  proposal: Proposal,
  decision: "accept" | "reject" | "resolve",
) {
  await perform(async () => {
    await request(`/catalog/proposals/${proposal.id}/review`, "POST", {
      decision,
      ...(decision === "resolve"
        ? { resolved_id: resolutions.value[proposal.id] }
        : {}),
    });
    await Promise.all([loadProposals(), loadItems(), loadProducts()]);
  }, "Proposal reviewed.");
}

async function categoryAction(path: string, data: object, method = "POST") {
  await perform(async () => {
    await request(path, method, data);
    newCategory.value = "";
    await Promise.all([loadCategories(), loadItems()]);
  }, "Category updated.");
}
</script>

<template>
  <section>
    <h1>Catalog and ratings</h1>
    <p>Browse shared groceries, propose changes, and rate items or products.</p>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <div class="settings-grid">
      <article class="card">
        <h2>General groceries</h2>
        <form class="form" @submit.prevent="perform(() => loadItems())">
          <label>Search <input v-model="search" maxlength="100" /></label>
          <label
            >Category
            <select v-model="categoryFilter">
              <option value="">All categories</option>
              <option
                v-for="category in categories.filter((entry) => entry.active)"
                :key="category.id"
                :value="category.id"
              >
                {{ category.name }}
              </option>
            </select>
          </label>
          <button type="submit" :disabled="busy">Search</button>
        </form>
        <button
          v-if="categoryNext"
          type="button"
          @click="perform(() => loadCategories(categoryNext ?? 1))"
        >
          More categories
        </button>
        <ul>
          <li v-for="item in items" :key="item.id">
            <button type="button" @click="selectItem(item)">
              {{ item.name }}
            </button>
            (#{{ item.id }}) — {{ item.category.name }}
          </li>
        </ul>
        <button
          v-if="itemNext"
          type="button"
          @click="perform(() => loadItems(itemNext ?? 1))"
        >
          More groceries
        </button>
        <button type="button" @click="prepare('item', 'create')">
          Propose grocery
        </button>
      </article>
      <article v-if="selectedItem" class="card">
        <h2>{{ selectedItem.name }}</h2>
        <p>{{ selectedItem.category.name }}</p>
        <button type="button" @click="prepare('item', 'update')">
          Propose grocery edit
        </button>
        <RatingPanel
          :key="selectedItem.id"
          kind="item"
          :target-id="selectedItem.id"
        />
        <h3>Products</h3>
        <p v-if="!products.length">No specific products yet.</p>
        <ul>
          <li v-for="product in products" :key="product.id">
            <button type="button" @click="selectProduct(product)">
              {{ product.name }}
            </button>
            (#{{ product.id }})
            <span v-if="product.brand"> — {{ product.brand }}</span>
          </li>
        </ul>
        <button
          v-if="productNext"
          type="button"
          @click="perform(() => loadProducts(productNext ?? 1))"
        >
          More products
        </button>
        <button type="button" @click="prepare('product', 'create')">
          Propose product
        </button>
        <div v-if="selectedProduct">
          <h3>{{ selectedProduct.name }}</h3>
          <p>
            Brand: {{ selectedProduct.brand || "—" }}; variant:
            {{ selectedProduct.variant || "—" }}; package:
            {{ selectedProduct.package_info || "—" }}
          </p>
          <button type="button" @click="prepare('product', 'update')">
            Propose product edit
          </button>
          <RatingPanel
            :key="selectedProduct.id"
            kind="product"
            :target-id="selectedProduct.id"
          />
          <ProductPrices
            :key="`prices-${selectedProduct.id}`"
            :product-id="selectedProduct.id"
          />
          <RelatedRecipes
            :key="`recipes-${selectedProduct.id}`"
            :product-id="selectedProduct.id"
          />
        </div>
      </article>
      <article class="card">
        <h2>
          Propose {{ formOperation === "create" ? "a new" : "an edit to" }}
          {{ formKind }}
        </h2>
        <p v-if="formKind === 'product'">
          General grocery: {{ selectedItem?.name }}
        </p>
        <form class="form" @submit.prevent="submitProposal">
          <label
            >Name
            <input
              v-model="name"
              :maxlength="formKind === 'item' ? 100 : 150"
              required
          /></label>
          <label v-if="formKind === 'item'"
            >Category
            <select v-model.number="categoryId" required>
              <option :value="null" disabled>Choose a category</option>
              <option
                v-for="category in categories.filter((entry) => entry.active)"
                :key="category.id"
                :value="category.id"
              >
                {{ category.name }}
              </option>
            </select>
          </label>
          <template v-else>
            <label>
              General grocery ID
              <input
                v-model.number="productItemId"
                type="number"
                min="1"
                required
              />
            </label>
            <label>Brand <input v-model="brand" maxlength="100" /></label>
            <label>Variant <input v-model="variant" maxlength="100" /></label>
            <label
              >Package <input v-model="packageInfo" maxlength="100"
            /></label>
          </template>
          <button
            type="submit"
            :disabled="busy || (formKind === 'product' && !selectedItem)"
          >
            Submit proposal
          </button>
        </form>
      </article>
      <article class="card">
        <h2>Proposals</h2>
        <label v-if="currentUser?.is_admin"
          >Show
          <select
            v-model="proposalScope"
            @change="perform(() => loadProposals())"
          >
            <option value="mine">My proposals</option>
            <option value="all">All proposals</option>
          </select>
        </label>
        <p v-if="!proposals.length">No proposals.</p>
        <div
          v-for="proposal in proposals"
          :key="proposal.id"
          class="invitation"
        >
          <p>
            #{{ proposal.id }}: {{ proposal.operation }} {{ proposal.kind }} "{{
              proposal.data.name
            }}" — {{ proposal.status }}
          </p>
          <p>
            Proposer #{{ proposal.proposer_id
            }}<span v-if="proposal.target_id"
              >; original #{{ proposal.target_id }}</span
            ><span v-if="proposal.resolved_id"
              >; catalog #{{ proposal.resolved_id }}</span
            >
          </p>
          <p>{{ JSON.stringify(proposal.data) }}</p>
          <template
            v-if="currentUser?.is_admin && proposal.status === 'pending'"
          >
            <button
              type="button"
              :disabled="busy"
              @click="review(proposal, 'accept')"
            >
              Accept
            </button>
            <button
              type="button"
              :disabled="busy"
              @click="review(proposal, 'reject')"
            >
              Reject
            </button>
            <label
              >Existing {{ proposal.kind }} ID
              <input
                v-model.number="resolutions[proposal.id]"
                type="number"
                min="1"
            /></label>
            <button
              type="button"
              :disabled="busy || !resolutions[proposal.id]"
              @click="review(proposal, 'resolve')"
            >
              Resolve to existing
            </button>
          </template>
        </div>
        <button
          v-if="proposalNext"
          type="button"
          @click="perform(() => loadProposals(proposalNext ?? 1))"
        >
          More proposals
        </button>
      </article>
      <article v-if="currentUser?.is_admin" class="card">
        <h2>Manage categories</h2>
        <form
          class="form"
          @submit.prevent="
            categoryAction('/catalog/categories', { name: newCategory })
          "
        >
          <label
            >New category <input v-model="newCategory" maxlength="100" required
          /></label>
          <button type="submit" :disabled="busy">Add category</button>
        </form>
        <div
          v-for="category in categories"
          :key="category.id"
          class="invitation"
        >
          <p>
            {{ category.name }} <span v-if="!category.active">(retired)</span>
          </p>
          <form
            v-if="category.active"
            class="form"
            @submit.prevent="
              categoryAction(
                `/catalog/categories/${category.id}`,
                { name: categoryNames[category.id] },
                'PATCH',
              )
            "
          >
            <label
              >Rename
              <input
                v-model="categoryNames[category.id]"
                maxlength="100"
                required
            /></label>
            <button type="submit" :disabled="busy">Save name</button>
            <button
              type="button"
              :disabled="busy"
              @click="
                categoryAction(`/catalog/categories/${category.id}/retire`, {})
              "
            >
              Retire
            </button>
          </form>
          <form
            v-if="!category.merged_into_id"
            class="form"
            @submit.prevent="
              categoryAction(`/catalog/categories/${category.id}/merge`, {
                target_id: mergeTargets[category.id],
              })
            "
          >
            <label
              >Merge into
              <select v-model.number="mergeTargets[category.id]" required>
                <option
                  v-for="target in categories.filter(
                    (entry) => entry.active && entry.id !== category.id,
                  )"
                  :key="target.id"
                  :value="target.id"
                >
                  {{ target.name }}
                </option>
              </select>
            </label>
            <button
              type="submit"
              :disabled="busy || !mergeTargets[category.id]"
            >
              Merge category
            </button>
          </form>
        </div>
      </article>
    </div>
  </section>
</template>
