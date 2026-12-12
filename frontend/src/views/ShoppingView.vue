<script setup lang="ts">
import { onMounted, ref } from "vue";
import PriceRatingAnalysis from "../components/PriceRatingAnalysis.vue";
import {
  request,
  type GroceryItem,
  type MoneyTransaction,
  type Product,
  type Purchase,
  type ShoppingItem,
  type ShoppingList,
} from "../services/api";
import { currentUser } from "../stores/auth";

const units = ["count", "package", "g", "kg", "ml", "l"];
const lists = ref<ShoppingList[]>([]);
const listNext = ref<number | null>(null);
const selectedList = ref<number | null>(null);
const listName = ref("");
const listVersion = ref<number | null>(null);
const editingList = ref(false);
const showArchived = ref(false);
const items = ref<ShoppingItem[]>([]);
const itemNext = ref<number | null>(null);
const search = ref("");
const groceries = ref<GroceryItem[]>([]);
const groceryNext = ref<number | null>(null);
const selectedGrocery = ref<number | null>(null);
const products = ref<Product[]>([]);
const productNext = ref<number | null>(null);
const selectedProduct = ref<number | null>(null);
const itemId = ref<number | null>(null);
const itemVersion = ref<number | null>(null);
const itemQuantity = ref("1");
const itemUnit = ref("count");
const itemNote = ref("");
const itemCompleted = ref(false);
const expenses = ref<MoneyTransaction[]>([]);
const expenseNext = ref<number | null>(null);
const purchases = ref<Purchase[]>([]);
const purchaseNext = ref<number | null>(null);
const purchaseId = ref<number | null>(null);
const purchaseVersion = ref<number | null>(null);
const transactionId = ref<number | null>(null);
const purchaseDescription = ref("");
const purchaseQuantity = ref("1");
const purchaseUnit = ref("count");
const unitPrice = ref("");
const total = ref("");
const adjustment = ref("");
const linkedItem = ref<number | null>(null);
const revisions = ref<{ previous: Purchase; changed_at: string }[]>([]);
const revisionId = ref<number | null>(null);
const revisionNext = ref<number | null>(null);
const busy = ref(false);
const error = ref("");
const message = ref("");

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

async function loadLists(page = 1) {
  const result = await request<{
    lists: ShoppingList[];
    next_page: number | null;
  }>(
    `/shopping/lists?page=${page}&include_archived=${showArchived.value ? 1 : 0}`,
  );
  lists.value = page === 1 ? result.lists : [...lists.value, ...result.lists];
  listNext.value = result.next_page;
}

async function loadItems(page = 1) {
  if (selectedList.value === null) {
    items.value = [];
    itemNext.value = null;
    return;
  }
  const result = await request<{
    items: ShoppingItem[];
    next_page: number | null;
  }>(
    `/shopping/lists/${selectedList.value}/items?page=${page}&include_archived=${showArchived.value ? 1 : 0}`,
  );
  items.value = page === 1 ? result.items : [...items.value, ...result.items];
  itemNext.value = result.next_page;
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
  if (selectedGrocery.value === null) {
    products.value = [];
    productNext.value = null;
    return;
  }
  const result = await request<{
    products: Product[];
    next_page: number | null;
  }>(`/catalog/products?item_id=${selectedGrocery.value}&page=${page}`);
  products.value =
    page === 1 ? result.products : [...products.value, ...result.products];
  productNext.value = result.next_page;
}

async function selectGrocery() {
  selectedProduct.value = null;
  await loadProducts();
}

async function searchGroceries() {
  selectedGrocery.value = null;
  selectedProduct.value = null;
  products.value = [];
  productNext.value = null;
  await loadGroceries();
}

async function loadExpenses(page = 1) {
  const result = await request<{
    transactions: MoneyTransaction[];
    next_page: number | null;
  }>(`/money/transactions?page=${page}`);
  const rows = result.transactions.filter(
    (transaction) => transaction.kind === "expense",
  );
  expenses.value = page === 1 ? rows : [...expenses.value, ...rows];
  expenseNext.value = result.next_page;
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

onMounted(() =>
  perform(async () => {
    await Promise.all([
      loadLists(),
      loadGroceries(),
      loadExpenses(),
      loadPurchases(),
    ]);
  }),
);

async function saveList() {
  await perform(async () => {
    const result = await request<{ list: ShoppingList }>(
      editingList.value
        ? `/shopping/lists/${selectedList.value}`
        : "/shopping/lists",
      editingList.value ? "PATCH" : "POST",
      { name: listName.value, version: listVersion.value },
    );
    selectedList.value = result.list.id;
    editingList.value = false;
    listName.value = "";
    await Promise.all([loadLists(), loadItems()]);
  }, "Shopping list saved.");
}

function renameList() {
  const selected = lists.value.find((row) => row.id === selectedList.value);
  if (!selected) return;
  editingList.value = true;
  listName.value = selected.name;
  listVersion.value = selected.version;
}

async function changeList() {
  resetItem();
  linkedItem.value = null;
  editingList.value = false;
  listName.value = "";
  await loadItems();
}

async function changeArchivedVisibility() {
  selectedList.value = null;
  await changeList();
  await loadLists();
}

async function archiveList(list: ShoppingList) {
  await perform(
    async () => {
      await request(`/shopping/lists/${list.id}`, "PATCH", {
        name: list.name,
        version: list.version,
        archived: !list.archived,
      });
      if (!showArchived.value && !list.archived) selectedList.value = null;
      await Promise.all([loadLists(), loadItems()]);
    },
    list.archived ? "List restored." : "List archived.",
  );
}

async function selectCatalog(
  itemIdValue: number | null,
  productIdValue: number | null,
) {
  if (productIdValue !== null) {
    const result = await request<{ product: Product }>(
      `/catalog/products/${productIdValue}`,
    );
    selectedGrocery.value = result.product.item.id;
    if (!groceries.value.some((entry) => entry.id === result.product.item.id))
      groceries.value.push(result.product.item);
  } else {
    selectedGrocery.value = itemIdValue;
    if (
      itemIdValue !== null &&
      !groceries.value.some((entry) => entry.id === itemIdValue)
    ) {
      const result = await request<{ item: GroceryItem }>(
        `/catalog/items/${itemIdValue}`,
      );
      groceries.value.push(result.item);
    }
  }
  await loadProducts();
  if (
    productIdValue !== null &&
    !products.value.some((entry) => entry.id === productIdValue)
  ) {
    const result = await request<{ product: Product }>(
      `/catalog/products/${productIdValue}`,
    );
    products.value.push(result.product);
  }
  selectedProduct.value = productIdValue;
}

function resetItem() {
  itemId.value = null;
  itemVersion.value = null;
  itemQuantity.value = "1";
  itemUnit.value = "count";
  itemNote.value = "";
  itemCompleted.value = false;
}

async function editItem(item: ShoppingItem) {
  await perform(async () => {
    resetPurchase();
    await selectCatalog(item.item_id, item.product_id);
    itemId.value = item.id;
    itemVersion.value = item.version;
    itemQuantity.value = item.quantity;
    itemUnit.value = item.unit;
    itemNote.value = item.note ?? "";
    itemCompleted.value = item.completed_at !== null;
  });
}

async function saveItem() {
  await perform(async () => {
    await request(
      itemId.value
        ? `/shopping/items/${itemId.value}`
        : `/shopping/lists/${selectedList.value}/items`,
      itemId.value ? "PATCH" : "POST",
      {
        item_id: selectedProduct.value === null ? selectedGrocery.value : null,
        product_id: selectedProduct.value,
        quantity: itemQuantity.value,
        unit: itemUnit.value,
        note: itemNote.value,
        completed: itemCompleted.value,
        version: itemVersion.value,
      },
    );
    resetItem();
    await loadItems();
  }, "Shopping item saved.");
}

async function toggleItem(item: ShoppingItem) {
  await perform(
    async () => {
      await request(`/shopping/items/${item.id}`, "PATCH", {
        ...item,
        completed: item.completed_at === null,
      });
      await loadItems();
    },
    item.completed_at === null
      ? "Item completed; no purchase was created."
      : "Item reopened.",
  );
}

async function archiveItem(item: ShoppingItem) {
  await perform(
    async () => {
      await request(`/shopping/items/${item.id}`, "PATCH", {
        ...item,
        completed: item.completed_at !== null,
        archived: !item.archived,
      });
      await loadItems();
    },
    item.archived ? "Item restored." : "Item archived.",
  );
}

function resetPurchase() {
  purchaseId.value = null;
  purchaseVersion.value = null;
  transactionId.value = null;
  purchaseDescription.value = "";
  purchaseQuantity.value = "1";
  purchaseUnit.value = "count";
  unitPrice.value = "";
  total.value = "";
  adjustment.value = "";
  linkedItem.value = null;
}

async function editPurchase(purchase: Purchase) {
  await perform(async () => {
    resetItem();
    await selectCatalog(purchase.item_id, purchase.product_id);
    if (!expenses.value.some((entry) => entry.id === purchase.transaction_id)) {
      throw new Error("Load more expenses before correcting this purchase.");
    }
    purchaseId.value = purchase.id;
    purchaseVersion.value = purchase.version;
    transactionId.value = purchase.transaction_id;
    purchaseDescription.value = purchase.description;
    purchaseQuantity.value = purchase.quantity;
    purchaseUnit.value = purchase.unit;
    unitPrice.value = purchase.unit_price ?? "";
    total.value = purchase.total;
    adjustment.value = purchase.adjustment ?? "";
    linkedItem.value = purchase.shopping_item_id;
  });
}

async function savePurchase() {
  await perform(async () => {
    await request(
      purchaseId.value
        ? `/shopping/purchases/${purchaseId.value}`
        : "/shopping/purchases",
      purchaseId.value ? "PATCH" : "POST",
      {
        version: purchaseVersion.value,
        transaction_id: transactionId.value,
        product_id: selectedProduct.value,
        shopping_item_id: linkedItem.value,
        description: purchaseDescription.value,
        quantity: purchaseQuantity.value,
        unit: purchaseUnit.value,
        unit_price: unitPrice.value || null,
        total: total.value,
        adjustment: adjustment.value || null,
      },
    );
    resetPurchase();
    revisionId.value = null;
    await loadPurchases();
  }, "Purchase item saved.");
}

async function loadRevisions(id: number, page = 1) {
  const result = await request<{
    revisions: typeof revisions.value;
    next_page: number | null;
  }>(`/shopping/purchases/${id}/revisions?page=${page}`);
  revisions.value =
    page === 1 ? result.revisions : [...revisions.value, ...result.revisions];
  revisionId.value = id;
  revisionNext.value = result.next_page;
}
</script>

<template>
  <section>
    <h1>Shopping and purchases</h1>
    <p>
      Lists are plans. Completing an item does not record a purchase or change
      inventory.
    </p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <div class="settings-grid">
      <article class="card">
        <h2>Shopping lists</h2>
        <label
          >Shopping list
          <select v-model.number="selectedList" @change="perform(changeList)">
            <option :value="null">Choose a list</option>
            <option v-for="list in lists" :key="list.id" :value="list.id">
              {{ list.name }}{{ list.archived ? " (archived)" : "" }}
            </option>
          </select>
        </label>
        <label
          ><input
            v-model="showArchived"
            type="checkbox"
            @change="perform(changeArchivedVisibility)"
          />
          Show archived plans</label
        >
        <button
          v-if="listNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadLists(listNext ?? 1))"
        >
          More lists
        </button>
        <button
          v-if="selectedList && currentUser?.role === 'read-and-write'"
          type="button"
          :disabled="busy"
          @click="renameList"
        >
          Rename list
        </button>
        <template v-for="list in lists" :key="`archive-${list.id}`">
          <button
            v-if="
              list.id === selectedList && currentUser?.role === 'read-and-write'
            "
            type="button"
            :disabled="busy"
            @click="archiveList(list)"
          >
            {{ list.archived ? "Restore list" : "Archive list" }}
          </button>
        </template>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="saveList"
        >
          <label
            >{{ editingList ? "New list name" : "List name" }}
            <input v-model="listName" maxlength="100" required />
          </label>
          <button type="submit" :disabled="busy">
            {{ editingList ? "Save name" : "Create list" }}
          </button>
          <button
            v-if="editingList"
            type="button"
            @click="
              editingList = false;
              listName = '';
            "
          >
            Cancel
          </button>
        </form>
        <p v-if="selectedList && !items.length">No items in this list.</p>
        <div v-for="item in items" :key="item.id" class="invitation">
          <p>
            {{ item.category }} — {{ item.name }}: {{ item.quantity }}
            {{ item.unit }}
            <strong v-if="item.completed_at">
              (completed {{ item.completed_at }})</strong
            >
            <strong v-if="item.archived"> (archived)</strong>
          </p>
          <p v-if="item.note">{{ item.note }}</p>
          <template v-if="currentUser?.role === 'read-and-write'">
            <button type="button" :disabled="busy" @click="toggleItem(item)">
              {{ item.completed_at ? "Reopen" : "Complete" }}
            </button>
            <button type="button" :disabled="busy" @click="editItem(item)">
              Edit item
            </button>
            <button type="button" :disabled="busy" @click="archiveItem(item)">
              {{ item.archived ? "Restore item" : "Archive item" }}
            </button>
          </template>
        </div>
        <button
          v-if="itemNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadItems(itemNext ?? 1))"
        >
          More list items
        </button>
      </article>
      <article class="card">
        <h2>Choose catalog item</h2>
        <p>
          The selected grocery and optional product are used in the forms below.
        </p>
        <form class="form" @submit.prevent="perform(searchGroceries)">
          <label>Find grocery <input v-model="search" maxlength="100" /></label>
          <button type="submit" :disabled="busy">Search groceries</button>
        </form>
        <label
          >General grocery
          <select
            v-model.number="selectedGrocery"
            @change="perform(selectGrocery)"
          >
            <option :value="null">Choose a grocery</option>
            <option v-for="item in groceries" :key="item.id" :value="item.id">
              {{ item.name }} — {{ item.category.name }}
            </option>
          </select>
        </label>
        <button
          v-if="groceryNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadGroceries(groceryNext ?? 1))"
        >
          More groceries
        </button>
        <label
          >Specific product (optional)
          <select v-model.number="selectedProduct">
            <option :value="null">No specific product</option>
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
          @click="perform(() => loadProducts(productNext ?? 1))"
        >
          More products
        </button>
      </article>
      <article class="card">
        <h2>{{ itemId ? "Edit shopping item" : "Add shopping item" }}</h2>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="saveItem"
        >
          <fieldset class="money-fields" :disabled="busy">
            <label
              >Planned quantity
              <input v-model="itemQuantity" inputmode="decimal" required
            /></label>
            <label
              >Planned unit
              <select v-model="itemUnit">
                <option v-for="unit in units" :key="unit">{{ unit }}</option>
              </select></label
            >
            <label>Note <input v-model="itemNote" maxlength="500" /></label>
            <button
              type="submit"
              :disabled="
                !selectedList ||
                !selectedGrocery ||
                (lists.find((list) => list.id === selectedList)?.archived &&
                  !itemId)
              "
            >
              Save shopping item
            </button>
            <button v-if="itemId" type="button" @click="resetItem">
              Cancel edit
            </button>
          </fieldset>
        </form>
      </article>
      <article class="card">
        <h2>
          {{ purchaseId ? "Correct purchase item" : "Record purchase item" }}
        </h2>
        <p>
          First record an expense on the Money page. An item without a selected
          product is unidentified.
        </p>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="savePurchase"
        >
          <fieldset class="money-fields" :disabled="busy">
            <label
              >Expense
              <select v-model.number="transactionId" required>
                <option :value="null" disabled>Choose an expense</option>
                <option
                  v-for="expense in expenses"
                  :key="expense.id"
                  :value="expense.id"
                >
                  {{ expense.date }} — {{ expense.description }} (€{{
                    expense.amount
                  }})
                </option>
              </select>
            </label>
            <button
              v-if="expenseNext"
              type="button"
              @click="perform(() => loadExpenses(expenseNext ?? 1))"
            >
              More expenses
            </button>
            <label
              >Link whole shopping item (optional)
              <select v-model.number="linkedItem">
                <option :value="null">None</option>
                <option
                  v-if="
                    linkedItem && !items.some((item) => item.id === linkedItem)
                  "
                  :value="linkedItem"
                >
                  Linked item #{{ linkedItem }}
                </option>
                <option v-for="item in items" :key="item.id" :value="item.id">
                  {{ item.name }} — {{ item.quantity }} {{ item.unit }}
                </option>
              </select>
            </label>
            <label
              >Purchase description
              <input v-model="purchaseDescription" maxlength="255" required
            /></label>
            <label
              >Purchased quantity
              <input v-model="purchaseQuantity" inputmode="decimal" required
            /></label>
            <label
              >Purchased unit
              <select v-model="purchaseUnit">
                <option v-for="unit in units" :key="unit">{{ unit }}</option>
              </select></label
            >
            <label
              >Unit price (€; optional)
              <input v-model="unitPrice" inputmode="decimal"
            /></label>
            <label
              >Total paid (€)
              <input v-model="total" inputmode="decimal" required
            /></label>
            <label
              >Adjustment (€; optional)
              <input v-model="adjustment" inputmode="decimal"
            /></label>
            <button type="submit">Save purchase item</button>
            <button v-if="purchaseId" type="button" @click="resetPurchase">
              Cancel correction
            </button>
          </fieldset>
        </form>
      </article>
      <article class="card">
        <h2>Purchase history</h2>
        <p v-if="!purchases.length">No purchases recorded.</p>
        <div
          v-for="purchase in purchases"
          :key="purchase.id"
          class="invitation"
        >
          <p>
            {{ purchase.date }} {{ purchase.time ?? "(time unknown)" }} ({{
              purchase.timezone
            }}): {{ purchase.description }}, {{ purchase.quantity }}
            {{ purchase.unit }}, total €{{ purchase.total }}, unit price
            {{
              purchase.unit_price === null
                ? "unknown"
                : `€${purchase.unit_price}`
            }}.
          </p>
          <p>
            Expense #{{ purchase.transaction_id
            }}<span v-if="purchase.shopping_item_id"
              >; shopping item #{{ purchase.shopping_item_id }}</span
            >
          </p>
          <button
            v-if="currentUser?.role === 'read-and-write'"
            type="button"
            :disabled="busy"
            @click="editPurchase(purchase)"
          >
            Correct purchase
          </button>
          <button
            type="button"
            :disabled="busy"
            @click="perform(() => loadRevisions(purchase.id))"
          >
            Purchase correction history
          </button>
          <div v-if="revisionId === purchase.id">
            <p v-if="!revisions.length">No corrections.</p>
            <p v-for="revision in revisions" :key="revision.changed_at">
              Previously: {{ revision.previous.description }},
              {{ revision.previous.quantity }} {{ revision.previous.unit }}, €{{
                revision.previous.total
              }}; changed {{ revision.changed_at }}.
            </p>
            <button
              v-if="revisionNext"
              type="button"
              :disabled="busy"
              @click="
                perform(() => loadRevisions(purchase.id, revisionNext ?? 1))
              "
            >
              More corrections
            </button>
          </div>
        </div>
        <button
          v-if="purchaseNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadPurchases(purchaseNext ?? 1))"
        >
          More purchases
        </button>
      </article>
      <PriceRatingAnalysis />
    </div>
  </section>
</template>
