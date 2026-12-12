<script setup lang="ts">
import { onMounted, ref } from "vue";
import {
  request,
  type GroceryItem,
  type InventoryEntry,
  type InventoryEvent,
  type Product,
  type Purchase,
  type ShoppingItem,
  type ShoppingList,
} from "../services/api";
import { currentUser } from "../stores/auth";

const units = ["count", "package", "g", "kg", "ml", "l"];
const locations = ["pantry", "refrigerator", "freezer", "bathroom", "other"];
const entries = ref<InventoryEntry[]>([]);
const entryNext = ref<number | null>(null);
const groceries = ref<GroceryItem[]>([]);
const groceryNext = ref<number | null>(null);
const products = ref<Product[]>([]);
const productNext = ref<number | null>(null);
const purchases = ref<Purchase[]>([]);
const purchaseNext = ref<number | null>(null);
const lists = ref<ShoppingList[]>([]);
const listNext = ref<number | null>(null);
const shoppingItems = ref<ShoppingItem[]>([]);
const shoppingItemNext = ref<number | null>(null);
const listId = ref<number | null>(null);
const shoppingItemId = ref<number | null>(null);
const events = ref<InventoryEvent[]>([]);
const eventNext = ref<number | null>(null);
const historyId = ref<number | null>(null);
const search = ref("");
const groceryId = ref<number | null>(null);
const productId = ref<number | null>(null);
const purchaseId = ref<number | null>(null);
const quantity = ref("1");
const unit = ref("count");
const acquisitionDate = ref(new Date().toLocaleDateString("en-CA"));
const location = ref("");
const note = ref("");
const operationEntry = ref<number | null>(null);
const operationKind = ref("consumption");
const operationQuantity = ref("1");
const operationUnit = ref("count");
const operationNote = ref("");
const busy = ref(false);
const error = ref("");
const message = ref("");

let pendingPayload = "";
let pendingKey = "";
function operationKey(payload: object): string {
  const serialized = JSON.stringify(payload);
  if (serialized !== pendingPayload) {
    pendingPayload = serialized;
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6]! & 0x0f) | 0x40;
    bytes[8] = (bytes[8]! & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) =>
      byte.toString(16).padStart(2, "0"),
    ).join("");
    pendingKey = `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  return pendingKey;
}

async function perform(action: () => Promise<void>, success = "") {
  busy.value = true;
  error.value = "";
  message.value = "";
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

async function loadEntries(page = 1) {
  const result = await request<{
    entries: InventoryEntry[];
    next_page: number | null;
  }>(`/inventory/entries?page=${page}`);
  entries.value =
    page === 1 ? result.entries : [...entries.value, ...result.entries];
  entryNext.value = result.next_page;
}

async function loadGroceries(page = 1) {
  const params = new URLSearchParams({ q: search.value, page: String(page) });
  const result = await request<{
    items: GroceryItem[];
    next_page: number | null;
  }>(`/catalog/items?${params}`);
  groceries.value =
    page === 1 ? result.items : [...groceries.value, ...result.items];
  groceryNext.value = result.next_page;
}

async function loadProducts(page = 1) {
  if (groceryId.value === null) {
    products.value = [];
    productNext.value = null;
    return;
  }
  const result = await request<{
    products: Product[];
    next_page: number | null;
  }>(`/catalog/products?item_id=${groceryId.value}&page=${page}`);
  products.value =
    page === 1 ? result.products : [...products.value, ...result.products];
  productNext.value = result.next_page;
}

async function loadPurchases(page = 1) {
  const result = await request<{
    purchases: Purchase[];
    next_page: number | null;
  }>(`/shopping/purchases?page=${page}`);
  purchases.value =
    page === 1 ? result.purchases : [...purchases.value, ...result.purchases];
  purchaseNext.value = result.next_page;
}

async function loadLists(page = 1) {
  const result = await request<{
    lists: ShoppingList[];
    next_page: number | null;
  }>(`/shopping/lists?page=${page}`);
  lists.value = page === 1 ? result.lists : [...lists.value, ...result.lists];
  listNext.value = result.next_page;
}

async function loadShoppingItems(page = 1) {
  if (listId.value === null) {
    shoppingItems.value = [];
    shoppingItemNext.value = null;
    return;
  }
  const result = await request<{
    items: ShoppingItem[];
    next_page: number | null;
  }>(`/shopping/lists/${listId.value}/items?page=${page}`);
  shoppingItems.value =
    page === 1 ? result.items : [...shoppingItems.value, ...result.items];
  shoppingItemNext.value = result.next_page;
}

async function loadEvents(id: number, page = 1) {
  const result = await request<{
    events: InventoryEvent[];
    next_page: number | null;
  }>(`/inventory/entries/${id}/events?page=${page}`);
  historyId.value = id;
  events.value =
    page === 1 ? result.events : [...events.value, ...result.events];
  eventNext.value = result.next_page;
}

onMounted(() =>
  perform(async () => {
    await Promise.all([
      loadEntries(),
      loadGroceries(),
      loadPurchases(),
      loadLists(),
    ]);
  }),
);

async function createEntry() {
  const data = {
    item_id: productId.value === null ? groceryId.value : null,
    product_id: productId.value,
    quantity: quantity.value,
    unit: unit.value,
    acquisition_date: acquisitionDate.value,
    location: location.value,
    note: note.value,
    shopping_item_id: shoppingItemId.value,
  };
  await perform(async () => {
    await request("/inventory/entries", "POST", {
      ...data,
      request_key: operationKey(data),
    });
    await loadEntries();
    pendingPayload = "";
  }, "Stock added.");
}

async function addPurchase() {
  const data = { purchase_id: purchaseId.value, location: location.value };
  await perform(async () => {
    await request(`/inventory/purchases/${purchaseId.value}`, "POST", {
      location: location.value,
      request_key: operationKey(data),
    });
    await loadEntries();
    pendingPayload = "";
  }, "Purchase added in full.");
}

async function addOperation() {
  const row = entries.value.find((entry) => entry.id === operationEntry.value);
  if (!row) return;
  const data = {
    entry_id: row.id,
    version: row.version,
    kind: operationKind.value,
    quantity: operationQuantity.value,
    unit: operationUnit.value,
    note: operationNote.value,
  };
  await perform(async () => {
    await request(`/inventory/entries/${row.id}/events`, "POST", {
      ...data,
      request_key: operationKey(data),
    });
    if (historyId.value === row.id) await loadEvents(row.id);
    await loadEntries();
    pendingPayload = "";
  }, "Inventory updated.");
}
</script>

<template>
  <section>
    <h1>Inventory</h1>
    <p>
      Stock is separate from shopping lists and purchases. Depleted entries
      remain in history.
    </p>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>

    <div v-if="currentUser?.role === 'read-and-write'">
      <h2>Add stock manually</h2>
      <form
        @submit.prevent="
          perform(async () => {
            groceryId = null;
            productId = null;
            products = [];
            await loadGroceries();
          })
        "
      >
        <label>Search groceries <input v-model="search" /></label>
        <button :disabled="busy">Search</button>
      </form>
      <button
        v-if="groceryNext"
        type="button"
        :disabled="busy"
        @click="perform(() => loadGroceries(groceryNext!))"
      >
        More groceries
      </button>
      <form @submit.prevent="createEntry">
        <label
          >Grocery
          <select
            v-model="groceryId"
            required
            @change="
              perform(async () => {
                productId = null;
                await loadProducts();
              })
            "
          >
            <option :value="null">Choose a grocery</option>
            <option v-for="item in groceries" :key="item.id" :value="item.id">
              {{ item.name }}
            </option>
          </select>
        </label>
        <label
          >Specific product (optional)
          <select v-model="productId">
            <option :value="null">General grocery</option>
            <option
              v-for="product in products"
              :key="product.id"
              :value="product.id"
            >
              {{ product.name }}
            </option>
          </select>
        </label>
        <button
          v-if="productNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadProducts(productNext!))"
        >
          More products
        </button>
        <label
          >Quantity <input v-model="quantity" required inputmode="decimal"
        /></label>
        <label
          >Unit
          <select v-model="unit">
            <option v-for="value in units" :key="value">{{ value }}</option>
          </select></label
        >
        <label
          >Acquisition date
          <input v-model="acquisitionDate" type="date" required
        /></label>
        <label
          >Location
          <select v-model="location">
            <option value="">Unspecified</option>
            <option v-for="value in locations" :key="value">{{ value }}</option>
          </select></label
        >
        <label>Note <input v-model="note" maxlength="500" /></label>
        <label>
          Shopping list (optional)
          <select
            v-model="listId"
            @change="
              perform(async () => {
                shoppingItemId = null;
                await loadShoppingItems();
              })
            "
          >
            <option :value="null">No list</option>
            <option v-for="list in lists" :key="list.id" :value="list.id">
              {{ list.name }}
            </option>
          </select>
        </label>
        <button
          v-if="listNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadLists(listNext!))"
        >
          More lists
        </button>
        <label v-if="listId !== null">
          Linked list item (must match the full quantity)
          <select v-model="shoppingItemId">
            <option :value="null">No item</option>
            <option
              v-for="item in shoppingItems"
              :key="item.id"
              :value="item.id"
            >
              {{ item.name }} — {{ item.quantity }} {{ item.unit }}
            </option>
          </select>
        </label>
        <button
          v-if="shoppingItemNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadShoppingItems(shoppingItemNext!))"
        >
          More list items
        </button>
        <button :disabled="busy">Add stock</button>
      </form>

      <h2>Add a purchase</h2>
      <p>
        Each identified purchase can be added once, in full. Later purchase
        corrections do not change inventory.
      </p>
      <form @submit.prevent="addPurchase">
        <label
          >Purchase
          <select v-model="purchaseId" required>
            <option :value="null">Choose a purchase</option>
            <option
              v-for="purchase in purchases.filter(
                (row) => row.product_id !== null,
              )"
              :key="purchase.id"
              :value="purchase.id"
            >
              {{ purchase.date }} — {{ purchase.description }} ({{
                purchase.quantity
              }}
              {{ purchase.unit }})
            </option>
          </select>
        </label>
        <label
          >Location
          <select v-model="location">
            <option value="">Unspecified</option>
            <option v-for="value in locations" :key="value">{{ value }}</option>
          </select></label
        >
        <button :disabled="busy">Add purchase to inventory</button>
      </form>
      <button
        v-if="purchaseNext"
        type="button"
        :disabled="busy"
        @click="perform(() => loadPurchases(purchaseNext!))"
      >
        More purchases
      </button>

      <h2>Record a stock change</h2>
      <form @submit.prevent="addOperation">
        <label
          >Entry
          <select
            v-model="operationEntry"
            required
            @change="
              operationUnit =
                entries.find((entry) => entry.id === operationEntry)?.unit ??
                'count'
            "
          >
            <option :value="null">Choose stock</option>
            <option v-for="entry in entries" :key="entry.id" :value="entry.id">
              {{ entry.name }} — {{ entry.quantity }} {{ entry.unit }} ({{
                entry.acquisition_date
              }})
            </option>
          </select></label
        >
        <label
          >Operation
          <select v-model="operationKind">
            <option value="consumption">Consumption</option>
            <option value="removal">Removal</option>
            <option value="addition">Addition</option>
            <option value="adjustment_in">Adjustment increase</option>
            <option value="adjustment_out">Adjustment decrease</option>
          </select></label
        >
        <label
          >Quantity
          <input v-model="operationQuantity" required inputmode="decimal"
        /></label>
        <label
          >Unit
          <select v-model="operationUnit">
            <option v-for="value in units" :key="value">{{ value }}</option>
          </select></label
        >
        <label>Note <input v-model="operationNote" maxlength="500" /></label>
        <button :disabled="busy">Record change</button>
      </form>
    </div>

    <h2>Current stock and history</h2>
    <ul>
      <li v-for="entry in entries" :key="entry.id">
        {{ entry.name }} — {{ entry.quantity }} {{ entry.unit }} —
        {{ entry.status === "depleted" ? "Depleted" : "In stock" }} — acquired
        {{ entry.acquisition_date
        }}<span v-if="entry.location">, {{ entry.location }}</span>
        <span v-if="entry.shopping_item_id">
          — list item {{ entry.shopping_item_id }}</span
        >
        <span v-if="entry.purchase_id">
          — purchase {{ entry.purchase_id }}</span
        >
        <button
          type="button"
          :disabled="busy"
          @click="perform(() => loadEvents(entry.id))"
        >
          History
        </button>
      </li>
    </ul>
    <button
      v-if="entryNext"
      type="button"
      :disabled="busy"
      @click="perform(() => loadEntries(entryNext!))"
    >
      More stock
    </button>
    <div v-if="historyId !== null">
      <h3>Stock history</h3>
      <ul>
        <li v-for="event in events" :key="event.id">
          {{ event.created_at }} — {{ event.kind }}: {{ event.quantity }}
          {{ event.unit }}
          <span v-if="event.note"> — {{ event.note }}</span> (user
          {{ event.actor_id }}, {{ event.timezone }})
        </li>
      </ul>
      <button
        v-if="eventNext"
        type="button"
        :disabled="busy"
        @click="perform(() => loadEvents(historyId!, eventNext!))"
      >
        More history
      </button>
    </div>
  </section>
</template>
