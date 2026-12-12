<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import {
  request,
  type MoneyAccount,
  type MoneyCategory,
  type RecurringRule,
} from "../services/api";
import { currentUser } from "../stores/auth";

const props = defineProps<{
  accounts: MoneyAccount[];
  categories: MoneyCategory[];
  today: string;
}>();
const emit = defineEmits<{ changed: [] }>();
const rules = ref<RecurringRule[]>([]);
const nextPage = ref<number | null>(null);
const error = ref("");
const message = ref("");
const busy = ref(false);
const id = ref<number | null>(null);
const version = ref<number | null>(null);
const name = ref("");
const kind = ref<RecurringRule["kind"]>("expense");
const account = ref<number | null>(null);
const category = ref<number | null>(null);
const amount = ref("");
const frequency = ref<RecurringRule["frequency"]>("monthly");
const day = ref(1);
const month = ref(1);
const clock = ref("09:00");
const start = ref(props.today);
const end = ref("");
const active = ref(true);
const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
watch(frequency, (value) => {
  if (value === "weekly" && day.value > 7) day.value = 1;
});

async function load(page = 1) {
  const result = await request<{
    rules: RecurringRule[];
    next_page: number | null;
  }>(`/money/recurring-rules?page=${page}`);
  rules.value = page === 1 ? result.rules : [...rules.value, ...result.rules];
  nextPage.value = result.next_page;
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

onMounted(() => perform(() => load()));

function reset() {
  id.value = null;
  version.value = null;
  name.value = "";
  kind.value = "expense";
  account.value = null;
  category.value = null;
  amount.value = "";
  frequency.value = "monthly";
  day.value = 1;
  month.value = 1;
  clock.value = "09:00";
  start.value = props.today;
  end.value = "";
  active.value = true;
}

function edit(rule: RecurringRule) {
  id.value = rule.id;
  version.value = rule.version;
  name.value = rule.name;
  kind.value = rule.kind;
  account.value = rule.account_id;
  category.value = rule.category_id;
  amount.value = rule.amount;
  frequency.value = rule.frequency;
  day.value = rule.day;
  month.value = rule.month;
  clock.value = rule.time;
  start.value = rule.start_date;
  end.value = rule.end_date ?? "";
  active.value = rule.active;
}

async function save() {
  await perform(async () => {
    await request(
      id.value
        ? `/money/recurring-rules/${id.value}`
        : "/money/recurring-rules",
      id.value ? "PATCH" : "POST",
      {
        version: version.value,
        name: name.value,
        kind: kind.value,
        account_id: account.value,
        category_id: category.value,
        amount: amount.value,
        frequency: frequency.value,
        day: day.value,
        month: month.value,
        time: clock.value,
        start_date: start.value,
        end_date: end.value || null,
        active: active.value,
      },
    );
    reset();
    await load();
    emit("changed");
  }, "Recurring rule saved.");
}

async function skip(rule: RecurringRule) {
  if (!window.confirm(`Skip the next occurrence of ${rule.name}?`)) return;
  await perform(async () => {
    await request(`/money/recurring-rules/${rule.id}/skip`, "POST", {
      version: rule.version,
    });
    await load();
    emit("changed");
  }, "Next occurrence skipped.");
}
</script>

<template>
  <article class="card">
    <h2>Recurring finances</h2>
    <p>
      Due occurrences are recorded automatically using the rule owner's current
      timezone.
    </p>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <p v-if="!rules.length">No recurring rules.</p>
    <div v-for="rule in rules" :key="rule.id" class="invitation">
      <p>
        {{ rule.name }} — {{ rule.kind }} €{{ rule.amount }} ({{
          rule.frequency
        }})
      </p>
      <p>
        {{ rule.active ? "Active" : "Inactive" }}; starting
        {{ rule.start_date }}; {{ rule.time }} {{ rule.owner_timezone }}
      </p>
      <p>
        {{
          rule.frequency === "weekly"
            ? weekdays[rule.day - 1]
            : `Day ${rule.day}`
        }}
        <span v-if="rule.frequency === 'yearly'">
          of month {{ rule.month }}</span
        >
        <span v-if="rule.end_date">; ends {{ rule.end_date }}</span>
      </p>
      <p>
        {{
          accounts.find((item) => item.id === rule.account_id)?.name ??
          `#${rule.account_id}`
        }};
        {{
          categories.find((item) => item.id === rule.category_id)?.name ??
          `#${rule.category_id}`
        }}
      </p>
      <template v-if="currentUser?.role === 'read-and-write'">
        <button type="button" :disabled="busy" @click="edit(rule)">
          Edit rule
        </button>
        <button
          v-if="rule.active"
          type="button"
          :disabled="busy"
          @click="skip(rule)"
        >
          Skip next occurrence
        </button>
      </template>
    </div>
    <button
      v-if="nextPage"
      type="button"
      :disabled="busy"
      @click="perform(() => load(nextPage ?? 1))"
    >
      More rules
    </button>
    <form
      v-if="currentUser?.role === 'read-and-write'"
      class="form"
      @submit.prevent="save"
    >
      <fieldset class="money-fields" :disabled="busy">
        <h3>{{ id ? "Edit recurring rule" : "Add recurring rule" }}</h3>
        <label>Name <input v-model="name" maxlength="255" required /></label>
        <label
          >Type
          <select v-model="kind">
            <option value="expense">Expense</option>
            <option value="income">Income</option>
          </select>
        </label>
        <label
          >Account
          <select v-model.number="account" required>
            <option :value="null" disabled>Choose an account</option>
            <option v-for="item in accounts" :key="item.id" :value="item.id">
              {{ item.name }}
            </option>
          </select>
        </label>
        <label
          >Category
          <select v-model.number="category" required>
            <option :value="null" disabled>Choose a category</option>
            <option v-for="item in categories" :key="item.id" :value="item.id">
              {{ item.name }}
            </option>
          </select>
        </label>
        <label
          >Recurring amount (€)
          <input v-model="amount" inputmode="decimal" required
        /></label>
        <label
          >Frequency
          <select v-model="frequency">
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
            <option value="yearly">Yearly</option>
          </select>
        </label>
        <label v-if="frequency === 'weekly'"
          >Weekday
          <select v-model.number="day">
            <option
              v-for="(label, index) in [
                'Monday',
                'Tuesday',
                'Wednesday',
                'Thursday',
                'Friday',
                'Saturday',
                'Sunday',
              ]"
              :key="label"
              :value="index + 1"
            >
              {{ label }}
            </option>
          </select>
        </label>
        <label v-else
          >Day of month
          <input v-model.number="day" type="number" min="1" max="31" required />
        </label>
        <label v-if="frequency === 'yearly'"
          >Month
          <input
            v-model.number="month"
            type="number"
            min="1"
            max="12"
            required
          />
        </label>
        <label
          >Time <input v-model="clock" type="time" step="1" required
        /></label>
        <label>Start date <input v-model="start" type="date" required /></label>
        <label>End date (optional) <input v-model="end" type="date" /></label>
        <label><input v-model="active" type="checkbox" /> Active</label>
        <button type="submit">Save recurring rule</button>
        <button v-if="id" type="button" @click="reset">Cancel edit</button>
      </fieldset>
    </form>
  </article>
</template>
