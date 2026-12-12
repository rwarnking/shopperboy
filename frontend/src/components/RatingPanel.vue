<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { request, type RatingEntry, type User } from "../services/api";
import { currentUser } from "../stores/auth";

const props = defineProps<{
  kind: "item" | "product" | "media";
  targetId: number;
}>();
const members = ref<User[]>([]);
const selectedUser = ref(currentUser.value?.id ?? 0);
const history = ref<RatingEntry[]>([]);
const nextPage = ref<number | null>(null);
const value = ref<number | null>(null);
const comment = ref("");
const error = ref("");
const message = ref("");
const loaded = ref(false);
const saving = ref(false);
let loadVersion = 0;

function displayTime(timestamp: string, timezone: string) {
  return new Date(timestamp).toLocaleString(undefined, { timeZone: timezone });
}

async function load(page = 1) {
  const version = ++loadVersion;
  if (page === 1) loaded.value = false;
  const params = new URLSearchParams({
    user_id: String(selectedUser.value),
    page: String(page),
  });
  if (props.kind !== "media") {
    params.set("kind", props.kind);
    params.set("target_id", String(props.targetId));
  }
  const result = await request<{
    history: RatingEntry[];
    next_page: number | null;
  }>(
    `${props.kind === "media" ? `/media/${props.targetId}/ratings` : "/ratings"}?${params}`,
  );
  if (version !== loadVersion) return;
  history.value =
    page === 1 ? result.history : [...history.value, ...result.history];
  nextPage.value = result.next_page;
  if (page === 1 && selectedUser.value === currentUser.value?.id) {
    value.value = result.history[0]?.value ?? null;
    comment.value = result.history[0]?.comment ?? "";
  }
  loaded.value = true;
}

async function perform(action: () => Promise<void>) {
  error.value = "";
  message.value = "";
  try {
    await action();
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "The request failed.";
  }
}

watch(
  () => [props.kind, props.targetId, selectedUser.value],
  () => perform(() => load()),
  { immediate: true },
);
onMounted(() =>
  perform(async () => {
    members.value = (await request<{ members: User[] }>("/household")).members;
  }),
);

async function save() {
  saving.value = true;
  await perform(async () => {
    const data = { value: value.value, comment: comment.value };
    await request(
      props.kind === "media" ? `/media/${props.targetId}/ratings` : "/ratings",
      "POST",
      props.kind === "media"
        ? data
        : { ...data, kind: props.kind, target_id: props.targetId },
    );
    await load();
    message.value = "Rating saved.";
  });
  saving.value = false;
}
</script>

<template>
  <section class="card">
    <h3>Ratings</h3>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <button
      v-if="error && !loaded"
      type="button"
      @click="perform(() => load())"
    >
      Retry ratings
    </button>
    <p v-if="message" role="status">{{ message }}</p>
    <label>
      Rating by
      <select v-model.number="selectedUser" :disabled="saving">
        <option v-for="member in members" :key="member.id" :value="member.id">
          {{ member.username }}
        </option>
      </select>
    </label>
    <p v-if="!loaded">Loading ratings…</p>
    <p v-else-if="!history.length">No rating yet.</p>
    <p v-else>
      Newest: {{ history[0]?.value }}/10
      <span v-if="history[0]?.comment"> — {{ history[0].comment }}</span>
    </p>
    <form
      v-if="
        selectedUser === currentUser?.id &&
        currentUser.role === 'read-and-write'
      "
      class="form"
      @submit.prevent="save"
    >
      <label
        >Rating (0–10)
        <input
          v-model.number="value"
          type="number"
          min="0"
          max="10"
          step="1"
          required
          :disabled="!loaded || saving"
      /></label>
      <label
        >Comment
        <textarea
          v-model="comment"
          maxlength="2000"
          :disabled="!loaded || saving"
        />
      </label>
      <button type="submit" :disabled="!loaded || saving">Save rating</button>
    </form>
    <details v-if="history.length">
      <summary>Rating history</summary>
      <ul>
        <li v-for="entry in history" :key="entry.created_at">
          {{ entry.value }}/10
          <span v-if="entry.comment"> — {{ entry.comment }}</span>
          <br />
          Created
          {{ displayTime(entry.created_at, entry.created_timezone) }} ({{
            entry.created_timezone
          }}), modified
          {{ displayTime(entry.modified_at, entry.modified_timezone) }} ({{
            entry.modified_timezone
          }})
        </li>
      </ul>
      <button
        v-if="nextPage"
        type="button"
        @click="perform(() => load(nextPage ?? 1))"
      >
        More history
      </button>
    </details>
  </section>
</template>
