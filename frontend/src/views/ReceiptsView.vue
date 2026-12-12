<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  request,
  uploadReceipt,
  ApiError,
  type Category,
  type GroceryItem,
  type MoneyAccount,
  type MoneyCategory,
  type Product,
  type Proposal,
  type Purchase,
} from "../services/api";
import { currentUser } from "../stores/auth";

interface ReceiptLine {
  description: string;
  quantity: string;
  unit: string;
  total: string;
  unit_price: string;
  category_id: number | null;
  product_id: number | null;
  proposal_id: number | null;
  inventory: boolean;
  location: string;
  grocery_id: number | null;
}
interface ReceiptHistory {
  transaction_id: number;
  store: string;
  date: string;
  total: string;
  lines: (Purchase & {
    proposal_id: number | null;
    proposal_status: string | null;
  })[];
}

const units = ["count", "package", "g", "kg", "ml", "l"];
const locations = ["pantry", "refrigerator", "freezer", "bathroom", "other"];
const accounts = ref<MoneyAccount[]>([]);
const moneyCategories = ref<MoneyCategory[]>([]);
const categories = ref<Category[]>([]);
const groceries = ref<GroceryItem[]>([]);
const products = ref<Product[]>([]);
const history = ref<ReceiptHistory[]>([]);
const historyNext = ref<number | null>(null);
const accountId = ref<number | null>(null);
const categoryId = ref<number | null>(null);
const store = ref("");
const date = ref("");
const total = ref("");
const lines = ref<ReceiptLine[]>([]);
const extractedText = ref("");
const error = ref("");
const message = ref("");
const busy = ref(false);
const pending = ref<object | null>(null);
const proposalChoice = ref<Record<number, number | null>>({});

function newLine(): ReceiptLine {
  return {
    description: "",
    quantity: "1",
    unit: "count",
    total: "",
    unit_price: "",
    category_id: null,
    product_id: null,
    proposal_id: null,
    inventory: false,
    location: "",
    grocery_id: null,
  };
}
function cents(value: string): bigint | null {
  if (!/^\d{1,12}(?:\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole!) * 100n + BigInt(fraction.padEnd(2, "0"));
}
const itemized = computed(() => {
  const prices = lines.value.map((line) => cents(line.total));
  return prices.some((price) => price === null)
    ? null
    : prices.reduce<bigint>((sum, price) => sum + (price ?? 0n), 0n);
});
const discrepancy = computed(() => {
  const amount = cents(total.value);
  return amount === null || itemized.value === null
    ? null
    : amount - itemized.value;
});
function formatCents(value: bigint | null) {
  if (value === null) return "—";
  const sign = value < 0n ? "-" : "";
  const absolute = value < 0n ? -value : value;
  return `${sign}${absolute / 100n}.${String(absolute % 100n).padStart(2, "0")}`;
}
function suggestions(line: ReceiptLine) {
  const words = line.description
    .toLowerCase()
    .split(/\s+/)
    .filter((word) => word.length > 2);
  return products.value.filter((product) =>
    words.some((word) => product.name.toLowerCase().includes(word)),
  );
}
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
async function allPages<T>(path: string, key: string): Promise<T[]> {
  const rows: T[] = [];
  let page: number | null = 1;
  while (page !== null) {
    const result: {
      [key: string]: T[] | number | null;
      next_page: number | null;
    } = await request(`${path}?page=${page}`);
    rows.push(...(result[key] as T[]));
    page = result.next_page;
  }
  return rows;
}
async function loadHistory(page = 1) {
  const result = await request<{
    receipts: ReceiptHistory[];
    next_page: number | null;
  }>(`/receipts?page=${page}`);
  history.value =
    page === 1 ? result.receipts : [...history.value, ...result.receipts];
  historyNext.value = result.next_page;
}
onMounted(() =>
  perform(async () => {
    [
      accounts.value,
      moneyCategories.value,
      categories.value,
      groceries.value,
      products.value,
    ] = await Promise.all([
      allPages<MoneyAccount>("/money/accounts", "accounts"),
      allPages<MoneyCategory>("/money/categories", "categories"),
      allPages<Category>("/catalog/categories", "categories"),
      allPages<GroceryItem>("/catalog/items", "items"),
      allPages<Product>("/catalog/products", "products"),
    ]);
    await loadHistory();
  }),
);
async function upload(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  if (!file) return;
  await perform(async () => {
    if (file.size > 10 * 1024 * 1024)
      throw new Error("Images must not exceed 10 MiB.");
    const result = await uploadReceipt<{
      text: string;
      proposal: {
        store: string;
        date: string;
        total: string;
        lines: Partial<ReceiptLine>[];
      };
    }>(file);
    extractedText.value = result.text;
    store.value = result.proposal.store;
    date.value = result.proposal.date;
    total.value = result.proposal.total;
    lines.value = result.proposal.lines.map((line) => ({
      ...newLine(),
      ...line,
    }));
  }, "Extraction complete. Review every field before confirming.");
}
async function propose(line: ReceiptLine) {
  await perform(async () => {
    const result = await request<{ proposal: Proposal }>(
      "/catalog/proposals",
      "POST",
      {
        kind: "product",
        operation: "create",
        data: {
          name: line.description,
          item_id: line.grocery_id,
          brand: null,
          variant: null,
          package_info: null,
        },
      },
    );
    line.proposal_id = result.proposal.id;
    line.product_id = null;
    line.inventory = false;
  }, "Product proposed for admin review.");
}
async function confirm() {
  await perform(async () => {
    if (!pending.value) {
      pending.value = {
        request_key: crypto.randomUUID(),
        account_id: accountId.value,
        category_id: categoryId.value,
        store: store.value,
        date: date.value,
        total: total.value,
        lines: lines.value.map(({ grocery_id: _grocery, ...line }) => line),
      };
    }
    try {
      await request("/receipts/confirm", "POST", pending.value);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status < 500) pending.value = null;
      throw cause;
    }
    pending.value = null;
    store.value = "";
    date.value = "";
    total.value = "";
    lines.value = [];
    extractedText.value = "";
    await loadHistory();
  }, "Receipt confirmed.");
}
async function attach(purchaseId: number) {
  await perform(async () => {
    await request(`/receipts/purchases/${purchaseId}/proposal`, "POST", {
      proposal_id: proposalChoice.value[purchaseId],
    });
    await loadHistory();
  }, "Proposal linked.");
}
</script>

<template>
  <section>
    <h1>Receipts</h1>
    <p>
      OCR runs locally. Images are discarded immediately after extraction;
      review all suggestions.
    </p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <p v-if="pending" role="alert">
      Confirmation may have succeeded. Retry without changing the receipt to
      avoid duplicates.
    </p>
    <fieldset
      :disabled="busy || !!pending || currentUser?.role !== 'read-and-write'"
    >
      <label>
        Upload a receipt (JPEG, PNG or WebP, up to 10 MiB)
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          @change="upload"
        />
      </label>
      <label>
        Photograph a receipt
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          @change="upload"
        />
      </label>
      <details v-if="extractedText">
        <summary>Extracted text</summary>
        <pre>{{ extractedText }}</pre>
      </details>
      <label>Store <input v-model="store" maxlength="255" /></label>
      <label>Date <input v-model="date" type="date" /></label>
      <label>Total (€) <input v-model="total" inputmode="decimal" /></label>
      <label
        >Payment account
        <select v-model="accountId">
          <option :value="null">Choose account</option>
          <option
            v-for="account in accounts"
            :key="account.id"
            :value="account.id"
          >
            {{ account.name }}
          </option>
        </select>
      </label>
      <label
        >Expense category
        <select v-model="categoryId">
          <option :value="null">Choose category</option>
          <option
            v-for="category in moneyCategories"
            :key="category.id"
            :value="category.id"
          >
            {{ category.name }}
          </option>
        </select>
      </label>
      <h2>Items</h2>
      <fieldset v-for="(line, index) in lines" :key="index">
        <legend>Item {{ index + 1 }}</legend>
        <label>Name <input v-model="line.description" maxlength="255" /></label>
        <label
          >Quantity <input v-model="line.quantity" inputmode="decimal"
        /></label>
        <label
          >Unit
          <select v-model="line.unit">
            <option v-for="unit in units" :key="unit">{{ unit }}</option>
          </select></label
        >
        <label
          >Total paid (€) <input v-model="line.total" inputmode="decimal"
        /></label>
        <label
          >Unit price (€), optional
          <input v-model="line.unit_price" inputmode="decimal"
        /></label>
        <label
          >Category
          <select v-model="line.category_id">
            <option :value="null">Not identified</option>
            <option
              v-for="category in categories"
              :key="category.id"
              :value="category.id"
            >
              {{ category.name }}
            </option>
          </select>
        </label>
        <label
          >Suggested product
          <select
            v-model="line.product_id"
            @change="
              line.proposal_id = null;
              line.inventory = false;
            "
          >
            <option :value="null">Unidentified</option>
            <optgroup v-if="suggestions(line).length" label="Possible matches">
              <option
                v-for="product in suggestions(line)"
                :key="product.id"
                :value="product.id"
              >
                {{ product.name }} — {{ product.item.name }}
              </option>
            </optgroup>
            <optgroup label="All products">
              <option
                v-for="product in products"
                :key="product.id"
                :value="product.id"
              >
                {{ product.name }} — {{ product.item.name }}
              </option>
            </optgroup>
          </select>
        </label>
        <template v-if="!line.product_id">
          <p>
            Identify this item or propose a product; it can remain unidentified.
          </p>
          <label
            >Grocery for proposal
            <select v-model="line.grocery_id">
              <option :value="null">Choose grocery</option>
              <option
                v-for="grocery in groceries"
                :key="grocery.id"
                :value="grocery.id"
              >
                {{ grocery.name }}
              </option>
            </select>
          </label>
          <button
            type="button"
            :disabled="!line.grocery_id || !!line.proposal_id"
            @click="propose(line)"
          >
            Propose product
          </button>
          <span v-if="line.proposal_id"
            >Proposal #{{ line.proposal_id }} submitted</span
          >
        </template>
        <label v-if="line.product_id"
          ><input v-model="line.inventory" type="checkbox" /> Add to
          inventory</label
        >
        <label v-if="line.inventory"
          >Location
          <select v-model="line.location">
            <option value="">Unspecified</option>
            <option v-for="location in locations" :key="location">
              {{ location }}
            </option>
          </select>
        </label>
        <button type="button" @click="lines.splice(index, 1)">
          Remove item
        </button>
      </fieldset>
      <button type="button" @click="lines.push(newLine())">Add item</button>
    </fieldset>
    <p>
      Itemized: €{{ formatCents(itemized) }}; unitemized: €{{
        formatCents(discrepancy)
      }}
    </p>
    <p v-if="discrepancy !== null && discrepancy < 0n" class="error">
      Items exceed the receipt total.
    </p>
    <button
      v-if="currentUser?.role === 'read-and-write'"
      type="button"
      :disabled="
        busy || (!pending && (discrepancy === null || discrepancy < 0n))
      "
      @click="confirm"
    >
      {{ pending ? "Retry confirmation" : "Confirm receipt" }}
    </button>
    <h2>Confirmed receipts</h2>
    <article v-for="receipt in history" :key="receipt.transaction_id">
      <h3>{{ receipt.store }} — {{ receipt.date }} — €{{ receipt.total }}</h3>
      <ul>
        <li v-for="line in receipt.lines" :key="line.id">
          {{ line.description }}: {{ line.quantity }} {{ line.unit }}, €{{
            line.total
          }}
          <span v-if="line.product_id"> — product #{{ line.product_id }}</span>
          <span v-else>
            — unidentified<span v-if="line.proposal_id"
              >, proposal #{{ line.proposal_id }} ({{
                line.proposal_status
              }})</span
            ></span
          >
          <template
            v-if="!line.product_id && currentUser?.role === 'read-and-write'"
          >
            <label
              >Link product proposal ID
              <input
                v-model.number="proposalChoice[line.id]"
                type="number"
                min="1"
            /></label>
            <button
              type="button"
              :disabled="busy || !proposalChoice[line.id]"
              @click="attach(line.id)"
            >
              Link proposal
            </button>
          </template>
        </li>
      </ul>
      <p>
        To identify a purchase with an existing product, use
        <RouterLink to="/shopping">Shopping</RouterLink>. Add identified
        purchases to stock in
        <RouterLink to="/inventory">Inventory</RouterLink>.
      </p>
    </article>
    <button
      v-if="historyNext"
      type="button"
      :disabled="busy"
      @click="perform(() => loadHistory(historyNext!))"
    >
      More receipts
    </button>
  </section>
</template>
