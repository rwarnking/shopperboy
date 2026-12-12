<script setup lang="ts">
import { onMounted, ref } from "vue";
import RecurringRules from "../components/RecurringRules.vue";
import {
  request,
  type MoneyAccount,
  type MoneyCategory,
  type MoneyOverview,
  type MoneyTransaction,
  type MoneyTransfer,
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
const period = ref("current_month");
const month = ref(today.slice(0, 7));
const start = ref(today.slice(0, 8) + "01");
const end = ref(today);
const overview = ref<MoneyOverview | null>(null);
const categories = ref<MoneyCategory[]>([]);
const categoryNext = ref<number | null>(null);
const transactions = ref<MoneyTransaction[]>([]);
const transactionNext = ref<number | null>(null);
const transfers = ref<MoneyTransfer[]>([]);
const transferNext = ref<number | null>(null);
const defaultAccount = ref<number | null>(null);
const error = ref("");
const message = ref("");
const busy = ref(false);
const accountId = ref<number | null>(null);
const accountVersion = ref<number | null>(null);
const accountName = ref("");
const accountKind = ref<MoneyAccount["kind"]>("bank");
const openingAmount = ref("0.00");
const openingDate = ref(today);
const categoryName = ref("");
const transactionId = ref<number | null>(null);
const transactionVersion = ref<number | null>(null);
const kind = ref<MoneyTransaction["kind"]>("expense");
const transactionAccount = ref<number | null>(null);
const transactionCategory = ref<number | null>(null);
const transactionAmount = ref("");
const transactionDate = ref(today);
const transactionTime = ref("");
const description = ref("");
const source = ref("Manual");
const transferSource = ref<number | null>(null);
const transferId = ref<number | null>(null);
const transferVersion = ref<number | null>(null);
const transferDestination = ref<number | null>(null);
const transferAmount = ref("");
const transferDate = ref(today);
const transferTime = ref("");
const transferDescription = ref("");
const revisions = ref<
  { previous: MoneyTransaction; changed_at: string; timezone: string }[]
>([]);
const revisionNext = ref<number | null>(null);
const revisionTransaction = ref<number | null>(null);
const accountHistory = ref<{ previous: MoneyAccount; changed_at: string }[]>(
  [],
);
const accountHistoryId = ref<number | null>(null);
const accountHistoryNext = ref<number | null>(null);
const transferHistory = ref<{ previous: MoneyTransfer; changed_at: string }[]>(
  [],
);
const transferHistoryId = ref<number | null>(null);
const transferHistoryNext = ref<number | null>(null);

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

async function loadOverview() {
  const params = new URLSearchParams({ period: period.value });
  if (period.value === "month") params.set("month", month.value);
  if (period.value === "custom") {
    params.set("start", start.value);
    params.set("end", end.value);
  }
  overview.value = await request<MoneyOverview>(`/money/overview?${params}`);
}

async function loadCategories(page = 1) {
  const result = await request<{
    categories: MoneyCategory[];
    next_page: number | null;
  }>(`/money/categories?page=${page}`);
  categories.value =
    page === 1
      ? result.categories
      : [...categories.value, ...result.categories];
  categoryNext.value = result.next_page;
}

async function loadTransactions(page = 1) {
  const result = await request<{
    transactions: MoneyTransaction[];
    next_page: number | null;
  }>(`/money/transactions?page=${page}`);
  transactions.value =
    page === 1
      ? result.transactions
      : [...transactions.value, ...result.transactions];
  transactionNext.value = result.next_page;
}

async function loadTransfers(page = 1) {
  const result = await request<{
    transfers: MoneyTransfer[];
    next_page: number | null;
  }>(`/money/transfers?page=${page}`);
  transfers.value =
    page === 1 ? result.transfers : [...transfers.value, ...result.transfers];
  transferNext.value = result.next_page;
}

async function loadDefault() {
  const result = await request<{ account_id: number | null }>(
    "/money/default-payment",
  );
  defaultAccount.value = result.account_id;
  if (!transactionId.value) transactionAccount.value = result.account_id;
}

function refreshAfterRecurring() {
  return perform(async () => {
    await Promise.all([loadOverview(), loadTransactions()]);
  });
}

onMounted(() =>
  perform(async () => {
    await Promise.all([
      loadOverview(),
      loadCategories(),
      loadTransactions(),
      loadTransfers(),
      loadDefault(),
    ]);
  }),
);

async function saveAccount() {
  await perform(async () => {
    const data = {
      name: accountName.value,
      kind: accountKind.value,
      opening_amount: openingAmount.value,
      opening_date: openingDate.value,
      version: accountVersion.value,
    };
    await request(
      accountId.value
        ? `/money/accounts/${accountId.value}`
        : "/money/accounts",
      accountId.value ? "PATCH" : "POST",
      data,
    );
    resetAccount();
    await loadOverview();
  }, "Account saved.");
}

function resetAccount() {
  accountId.value = null;
  accountVersion.value = null;
  accountName.value = "";
  accountKind.value = "bank";
  openingAmount.value = "0.00";
  openingDate.value = today;
}

function editAccount(account: MoneyAccount) {
  accountId.value = account.id;
  accountVersion.value = account.version;
  accountName.value = account.name;
  accountKind.value = account.kind;
  openingAmount.value = account.opening_amount;
  openingDate.value = account.opening_date;
}

async function saveCategory() {
  await perform(async () => {
    await request("/money/categories", "POST", { name: categoryName.value });
    categoryName.value = "";
    await loadCategories();
  }, "Category added.");
}

async function saveDefault() {
  await perform(async () => {
    await request("/money/default-payment", "PATCH", {
      account_id: defaultAccount.value,
    });
    await loadDefault();
  }, "Default payment method saved.");
}

function editTransaction(transaction: MoneyTransaction) {
  transactionId.value = transaction.id;
  transactionVersion.value = transaction.version;
  kind.value = transaction.kind;
  transactionAccount.value = transaction.account_id;
  transactionCategory.value = transaction.category_id;
  transactionAmount.value = transaction.amount;
  transactionDate.value = transaction.date;
  transactionTime.value = transaction.time ?? "";
  description.value = transaction.description;
  source.value = transaction.source;
}

function resetTransaction() {
  transactionId.value = null;
  transactionVersion.value = null;
  kind.value = "expense";
  transactionAccount.value = defaultAccount.value;
  transactionCategory.value = null;
  transactionAmount.value = "";
  transactionDate.value = today;
  transactionTime.value = "";
  description.value = "";
  source.value = "Manual";
}

async function saveTransaction() {
  await perform(async () => {
    const data = {
      kind: kind.value,
      account_id: transactionAccount.value,
      category_id: transactionCategory.value,
      amount: transactionAmount.value,
      date: transactionDate.value,
      time: transactionTime.value || null,
      description: description.value,
      source: source.value,
      version: transactionVersion.value,
    };
    await request(
      transactionId.value
        ? `/money/transactions/${transactionId.value}`
        : "/money/transactions",
      transactionId.value ? "PATCH" : "POST",
      data,
    );
    resetTransaction();
    revisionTransaction.value = null;
    await Promise.all([loadOverview(), loadTransactions()]);
  }, "Transaction saved.");
}

async function loadRevisions(id: number, page = 1) {
  const result = await request<{
    revisions: typeof revisions.value;
    next_page: number | null;
  }>(`/money/transactions/${id}/revisions?page=${page}`);
  revisions.value =
    page === 1 ? result.revisions : [...revisions.value, ...result.revisions];
  revisionNext.value = result.next_page;
  revisionTransaction.value = id;
}

async function loadAccountHistory(id: number, page = 1) {
  const result = await request<{
    revisions: typeof accountHistory.value;
    next_page: number | null;
  }>(`/money/accounts/${id}/revisions?page=${page}`);
  accountHistory.value =
    page === 1
      ? result.revisions
      : [...accountHistory.value, ...result.revisions];
  accountHistoryNext.value = result.next_page;
  accountHistoryId.value = id;
}

async function loadTransferHistory(id: number, page = 1) {
  const result = await request<{
    revisions: typeof transferHistory.value;
    next_page: number | null;
  }>(`/money/transfers/${id}/revisions?page=${page}`);
  transferHistory.value =
    page === 1
      ? result.revisions
      : [...transferHistory.value, ...result.revisions];
  transferHistoryNext.value = result.next_page;
  transferHistoryId.value = id;
}

function editTransfer(transfer: MoneyTransfer) {
  transferId.value = transfer.id;
  transferVersion.value = transfer.version;
  transferSource.value = transfer.source_account_id;
  transferDestination.value = transfer.destination_account_id;
  transferAmount.value = transfer.amount;
  transferDate.value = transfer.date;
  transferTime.value = transfer.time ?? "";
  transferDescription.value = transfer.description ?? "";
}

function resetTransfer() {
  transferId.value = null;
  transferVersion.value = null;
  transferSource.value = null;
  transferDestination.value = null;
  transferAmount.value = "";
  transferDate.value = today;
  transferTime.value = "";
  transferDescription.value = "";
}

async function saveTransfer() {
  await perform(async () => {
    await request(
      transferId.value
        ? `/money/transfers/${transferId.value}`
        : "/money/transfers",
      transferId.value ? "PATCH" : "POST",
      {
        source_account_id: transferSource.value,
        destination_account_id: transferDestination.value,
        amount: transferAmount.value,
        date: transferDate.value,
        time: transferTime.value || null,
        description: transferDescription.value,
        version: transferVersion.value,
      },
    );
    resetTransfer();
    transferHistoryId.value = null;
    await Promise.all([loadOverview(), loadTransfers()]);
  }, "Transfer recorded.");
}

function accountNameFor(id: number) {
  return (
    overview.value?.accounts.find((account) => account.id === id)?.name ??
    `#${id}`
  );
}
</script>

<template>
  <section>
    <h1>Money</h1>
    <p>
      Recorded values only. Balances include opening amounts; savings do not.
    </p>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <div class="settings-grid">
      <article class="card">
        <h2>Financial overview</h2>
        <form class="form" @submit.prevent="perform(() => loadOverview())">
          <fieldset class="money-fields" :disabled="busy">
            <label
              >Period
              <select v-model="period">
                <option value="current_month">Current month</option>
                <option value="previous_month">Previous month</option>
                <option value="current_year">Current year</option>
                <option value="previous_year">Previous year</option>
                <option value="month">Selected month</option>
                <option value="custom">Custom range</option>
              </select>
            </label>
            <label v-if="period === 'month'"
              >Month <input v-model="month" type="month" required
            /></label>
            <template v-if="period === 'custom'">
              <label>From <input v-model="start" type="date" required /></label>
              <label>To <input v-model="end" type="date" required /></label>
            </template>
            <button type="submit" :disabled="busy">Show period</button>
          </fieldset>
        </form>
        <template v-if="overview">
          <p>{{ overview.period.start }} to {{ overview.period.end }}</p>
          <p v-if="!overview.period.has_data">
            No transactions recorded in this period.
          </p>
          <p>
            Income: €{{ overview.period.income }}; expenses: €{{
              overview.period.expenses
            }}
          </p>
          <p>
            Period savings: €{{ overview.period.savings }}; savings rate:
            {{
              overview.period.savings_rate === null
                ? "unavailable"
                : `${overview.period.savings_rate}%`
            }}
          </p>
          <p>
            Cumulative balance at period end:
            {{
              overview.balance === null ? "unavailable" : `€${overview.balance}`
            }}
          </p>
          <p>
            Balances are only as complete as the data entered. A balance is
            unavailable before opening or when an untimed entry cannot be placed
            reliably relative to an opening or day boundary.
          </p>
          <div
            v-for="comparison in [
              { label: 'Previous period', value: overview.previous },
              { label: 'Year over year', value: overview.year_over_year },
            ]"
            :key="comparison.label"
          >
            <h3>{{ comparison.label }}</h3>
            <p v-if="!comparison.value">
              No recorded transactions for comparison.
            </p>
            <p v-else>
              {{ comparison.value.period.start }} to
              {{ comparison.value.period.end }}: income €{{
                comparison.value.period.income
              }}
              ({{
                comparison.value.percent_change.income === null
                  ? "change unavailable"
                  : `${comparison.value.percent_change.income}%`
              }}), expenses €{{ comparison.value.period.expenses }} ({{
                comparison.value.percent_change.expenses === null
                  ? "change unavailable"
                  : `${comparison.value.percent_change.expenses}%`
              }}), savings €{{ comparison.value.period.savings }} ({{
                comparison.value.percent_change.savings === null
                  ? "change unavailable"
                  : `${comparison.value.percent_change.savings}%`
              }}).
            </p>
          </div>
          <h3>Money over time</h3>
          <div
            v-for="point in overview.series"
            :key="point.start"
            class="invitation"
          >
            <p>
              {{ point.start }} to {{ point.end
              }}<span v-if="!point.has_data"> (no recorded transactions)</span>
            </p>
            <p>
              Income €{{ point.income }}, expenses €{{ point.expenses }},
              savings €{{ point.savings }}, balance
              {{ point.balance === null ? "unavailable" : `€${point.balance}` }}
            </p>
          </div>
        </template>
      </article>
      <article class="card">
        <h2>Accounts and cash</h2>
        <p v-if="!overview?.accounts.length">
          Set up an account or cash balance with its opening amount and date.
        </p>
        <ul>
          <li v-for="account in overview?.accounts" :key="account.id">
            {{ account.name }} ({{ account.kind }}):
            {{
              account.balance === null ? "unavailable" : `€${account.balance}`
            }}
            <span>
              — opening €{{ account.opening_amount }} on
              {{ account.opening_date }} ({{ account.opening_timezone }})</span
            >
            <button
              v-if="currentUser?.role === 'read-and-write'"
              type="button"
              :disabled="busy"
              @click="editAccount(account)"
            >
              Correct account
            </button>
            <button
              type="button"
              :disabled="busy"
              @click="perform(() => loadAccountHistory(account.id))"
            >
              Correction history
            </button>
            <div v-if="accountHistoryId === account.id">
              <p v-if="!accountHistory.length">No corrections.</p>
              <p v-for="revision in accountHistory" :key="revision.changed_at">
                Previously: {{ revision.previous.name }}, €{{
                  revision.previous.opening_amount
                }}
                from {{ revision.previous.opening_date }} ({{
                  revision.previous.opening_timezone
                }}); changed {{ revision.changed_at }}
              </p>
              <button
                v-if="accountHistoryNext"
                type="button"
                :disabled="busy"
                @click="
                  perform(() =>
                    loadAccountHistory(account.id, accountHistoryNext ?? 1),
                  )
                "
              >
                More corrections
              </button>
            </div>
          </li>
        </ul>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="saveAccount"
        >
          <fieldset class="money-fields" :disabled="busy">
            <h3>{{ accountId ? "Correct account" : "Add account" }}</h3>
            <label
              >Account name
              <input v-model="accountName" maxlength="100" required
            /></label>
            <label
              >Account type
              <select v-model="accountKind" :disabled="accountId !== null">
                <option value="bank">Bank account</option>
                <option value="credit">Credit card</option>
                <option value="cash">Cash</option>
              </select>
            </label>
            <label
              >Opening amount (€)
              <input v-model="openingAmount" inputmode="decimal" required
            /></label>
            <label
              >Opening date <input v-model="openingDate" type="date" required
            /></label>
            <button type="submit" :disabled="busy">Save account</button>
            <button v-if="accountId" type="button" @click="resetAccount">
              Cancel correction
            </button>
          </fieldset>
        </form>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="saveDefault"
        >
          <fieldset class="money-fields" :disabled="busy">
            <label
              >Default payment method
              <select v-model.number="defaultAccount">
                <option :value="null">None</option>
                <option
                  v-for="account in overview?.accounts"
                  :key="account.id"
                  :value="account.id"
                >
                  {{ account.name }}
                </option>
              </select>
            </label>
            <button type="submit" :disabled="busy">Save default</button>
          </fieldset>
        </form>
      </article>
      <article class="card">
        <h2>Categories</h2>
        <ul>
          <li v-for="category in categories" :key="category.id">
            {{ category.name }}
          </li>
        </ul>
        <button
          v-if="categoryNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadCategories(categoryNext ?? 1))"
        >
          More categories
        </button>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="saveCategory"
        >
          <fieldset class="money-fields" :disabled="busy">
            <label
              >Category name
              <input v-model="categoryName" maxlength="100" required
            /></label>
            <button type="submit" :disabled="busy">Add category</button>
          </fieldset>
        </form>
      </article>
      <RecurringRules
        :accounts="overview?.accounts ?? []"
        :categories="categories"
        :today="today"
        @changed="refreshAfterRecurring"
      />
      <article class="card">
        <h2>
          {{ transactionId ? "Correct transaction" : "Record transaction" }}
        </h2>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="saveTransaction"
        >
          <fieldset class="money-fields" :disabled="busy">
            <label
              >Type
              <select v-model="kind">
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select></label
            >
            <label
              >Payment account
              <select v-model.number="transactionAccount" required>
                <option :value="null" disabled>Choose an account</option>
                <option
                  v-for="account in overview?.accounts"
                  :key="account.id"
                  :value="account.id"
                >
                  {{ account.name }}
                </option>
              </select>
            </label>
            <label
              >Transaction category
              <select v-model.number="transactionCategory" required>
                <option :value="null" disabled>Choose a category</option>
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
              >Amount (€)
              <input v-model="transactionAmount" inputmode="decimal" required
            /></label>
            <label
              >Transaction date
              <input v-model="transactionDate" type="date" required
            /></label>
            <label
              >Transaction time (optional)
              <input v-model="transactionTime" type="time" step="1"
            /></label>
            <label
              >Description
              <input v-model="description" maxlength="255" required
            /></label>
            <label
              >Source <input v-model="source" maxlength="100" required
            /></label>
            <button type="submit" :disabled="busy">Save transaction</button>
            <button
              v-if="transactionId"
              type="button"
              @click="resetTransaction"
            >
              Cancel correction
            </button>
          </fieldset>
        </form>
        <p v-else>Read-only members can view transactions.</p>
      </article>
      <article class="card">
        <h2>Transactions</h2>
        <p v-if="!transactions.length">No transactions recorded.</p>
        <div
          v-for="transaction in transactions"
          :key="transaction.id"
          class="invitation"
        >
          <p>
            {{ transaction.date
            }}<span v-if="transaction.time"> {{ transaction.time }}</span> ({{
              transaction.timezone
            }}) — {{ transaction.kind }} €{{ transaction.amount }}:
            {{ transaction.description }}
          </p>
          <p>
            {{ transaction.account }}; {{ transaction.category }}; source:
            {{ transaction.source }}; created {{ transaction.created_at }}; last
            modified {{ transaction.modified_at }}
            <span v-if="transaction.recurring_rule_id">
              ; recurring rule #{{ transaction.recurring_rule_id }}
            </span>
          </p>
          <button
            v-if="currentUser?.role === 'read-and-write'"
            type="button"
            :disabled="busy"
            @click="editTransaction(transaction)"
          >
            Correct transaction
          </button>
          <button
            type="button"
            :disabled="busy"
            @click="perform(() => loadRevisions(transaction.id))"
          >
            Correction history
          </button>
          <div v-if="revisionTransaction === transaction.id">
            <p v-if="!revisions.length">No corrections.</p>
            <p v-for="revision in revisions" :key="revision.changed_at">
              Previously: {{ revision.previous.date }}
              <span v-if="revision.previous.time">{{
                revision.previous.time
              }}</span>
              ({{ revision.previous.timezone }}) —
              {{ revision.previous.kind }} €{{ revision.previous.amount }}:
              {{ revision.previous.description }};
              {{ revision.previous.account }}; {{ revision.previous.category }};
              source {{ revision.previous.source }}; changed
              {{ revision.changed_at }} ({{ revision.timezone }})
            </p>
            <button
              v-if="revisionNext"
              type="button"
              :disabled="busy"
              @click="
                perform(() => loadRevisions(transaction.id, revisionNext ?? 1))
              "
            >
              More corrections
            </button>
          </div>
        </div>
        <button
          v-if="transactionNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadTransactions(transactionNext ?? 1))"
        >
          More transactions
        </button>
      </article>
      <article class="card">
        <h2>Transfers</h2>
        <p>
          Transfers move money between accounts and do not count as income or
          expenses.
        </p>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="saveTransfer"
        >
          <fieldset class="money-fields" :disabled="busy">
            <label
              >From account
              <select v-model.number="transferSource" required>
                <option :value="null" disabled>Choose an account</option>
                <option
                  v-for="account in overview?.accounts"
                  :key="account.id"
                  :value="account.id"
                >
                  {{ account.name }}
                </option>
              </select></label
            >
            <label
              >To account
              <select v-model.number="transferDestination" required>
                <option :value="null" disabled>Choose an account</option>
                <option
                  v-for="account in overview?.accounts"
                  :key="account.id"
                  :value="account.id"
                >
                  {{ account.name }}
                </option>
              </select></label
            >
            <label
              >Transfer amount (€)
              <input v-model="transferAmount" inputmode="decimal" required
            /></label>
            <label
              >Transfer date <input v-model="transferDate" type="date" required
            /></label>
            <label
              >Transfer time (optional)
              <input v-model="transferTime" type="time" step="1"
            /></label>
            <label
              >Transfer description
              <input v-model="transferDescription" maxlength="255"
            /></label>
            <button type="submit" :disabled="busy">
              {{ transferId ? "Save transfer correction" : "Record transfer" }}
            </button>
            <button v-if="transferId" type="button" @click="resetTransfer">
              Cancel correction
            </button>
          </fieldset>
        </form>
        <div
          v-for="transfer in transfers"
          :key="transfer.id"
          class="invitation"
        >
          <p>
            {{ transfer.date
            }}<span v-if="transfer.time"> {{ transfer.time }}</span> ({{
              transfer.timezone
            }}): {{ accountNameFor(transfer.source_account_id) }} →
            {{ accountNameFor(transfer.destination_account_id) }}, €{{
              transfer.amount
            }}
            <span v-if="transfer.description"
              >— {{ transfer.description }}</span
            >
          </p>
          <button
            v-if="currentUser?.role === 'read-and-write'"
            type="button"
            :disabled="busy"
            @click="editTransfer(transfer)"
          >
            Correct transfer
          </button>
          <button
            type="button"
            :disabled="busy"
            @click="perform(() => loadTransferHistory(transfer.id))"
          >
            Correction history
          </button>
          <div v-if="transferHistoryId === transfer.id">
            <p v-if="!transferHistory.length">No corrections.</p>
            <p v-for="revision in transferHistory" :key="revision.changed_at">
              Previously: {{ revision.previous.date }},
              <span v-if="revision.previous.time"
                >{{ revision.previous.time }},</span
              >
              ({{ revision.previous.timezone }}),
              {{ accountNameFor(revision.previous.source_account_id) }} →
              {{ accountNameFor(revision.previous.destination_account_id) }},
              €{{ revision.previous.amount }}
              <span v-if="revision.previous.description"
                >— {{ revision.previous.description }}</span
              >; changed {{ revision.changed_at }}
            </p>
            <button
              v-if="transferHistoryNext"
              type="button"
              :disabled="busy"
              @click="
                perform(() =>
                  loadTransferHistory(transfer.id, transferHistoryNext ?? 1),
                )
              "
            >
              More corrections
            </button>
          </div>
        </div>
        <button
          v-if="transferNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadTransfers(transferNext ?? 1))"
        >
          More transfers
        </button>
      </article>
    </div>
  </section>
</template>

<style scoped>
.money-fields {
  display: grid;
  gap: 0.6rem;
  min-width: 0;
  padding: 0;
  margin: 0;
  border: 0;
}
</style>
