<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import RatingPanel from "../components/RatingPanel.vue";
import {
  ApiError,
  request,
  type MediaActivity,
  type MediaItem,
} from "../services/api";
import { currentUser } from "../stores/auth";

const items = ref<MediaItem[]>([]);
const nextPage = ref<number | null>(null);
const children = ref<MediaItem[]>([]);
const childNext = ref<number | null>(null);
const selected = ref<MediaItem | null>(null);
const totalMinutes = ref(0);
const progressMinutes = ref<number | null>(null);
const activities = ref<MediaActivity[]>([]);
const activityNext = ref<number | null>(null);
const search = ref("");
const busy = ref(false);
const error = ref("");
const message = ref("");
const createKind = ref<MediaItem["kind"]>("movie");
const title = ref("");
const description = ref("");
const year = ref<number | null>(null);
const duration = ref<number | null>(null);
const number = ref<number | null>(null);
const creating = ref(false);
const editing = ref(false);
const completed = ref(false);
const startedAt = ref("");
const sessionDuration = ref<number | null>(null);
const sessionProgress = ref<number | null>(null);
const note = ref("");
const pendingActivity = ref<object | null>(null);

const canWrite = computed(() => currentUser.value?.role === "read-and-write");
const activityType = computed(() => {
  if (selected.value?.kind === "movie" || selected.value?.kind === "episode")
    return "watch";
  if (selected.value?.kind === "book") return "read";
  if (selected.value?.kind === "game") return "play";
  return null;
});
const percent = computed(() =>
  progressMinutes.value !== null && selected.value?.duration_minutes
    ? (progressMinutes.value / selected.value.duration_minutes) * 100
    : null,
);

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
async function loadItems(page = 1) {
  const params = new URLSearchParams({
    roots: "1",
    q: search.value,
    page: String(page),
  });
  const result = await request<{
    items: MediaItem[];
    next_page: number | null;
  }>(`/media?${params}`);
  items.value = page === 1 ? result.items : [...items.value, ...result.items];
  nextPage.value = result.next_page;
}
async function loadChildren(page = 1) {
  if (!selected.value || !["series", "season"].includes(selected.value.kind)) {
    children.value = [];
    childNext.value = null;
    return;
  }
  const result = await request<{
    items: MediaItem[];
    next_page: number | null;
  }>(`/media?parent_id=${selected.value.id}&page=${page}`);
  children.value =
    page === 1 ? result.items : [...children.value, ...result.items];
  childNext.value = result.next_page;
}
async function loadActivities(page = 1) {
  if (!selected.value) return;
  const result = await request<{
    activities: MediaActivity[];
    next_page: number | null;
  }>(`/media/${selected.value.id}/activities?page=${page}`);
  activities.value =
    page === 1
      ? result.activities
      : [...activities.value, ...result.activities];
  activityNext.value = result.next_page;
}
async function select(id: number) {
  const result = await request<{
    item: MediaItem;
    total_minutes: number;
    progress_minutes: number | null;
  }>(`/media/${id}`);
  selected.value = result.item;
  totalMinutes.value = result.total_minutes;
  progressMinutes.value = result.progress_minutes;
  creating.value = false;
  editing.value = false;
  await Promise.all([loadChildren(), loadActivities()]);
}
onMounted(() => perform(() => loadItems()));

function prepareCreate(kind: MediaItem["kind"]) {
  createKind.value = kind;
  title.value = "";
  description.value = "";
  year.value = null;
  duration.value = null;
  number.value = null;
  completed.value = false;
  creating.value = true;
  editing.value = false;
}
function prepareEdit() {
  if (!selected.value) return;
  title.value = selected.value.title;
  description.value = selected.value.description ?? "";
  year.value = selected.value.release_year;
  duration.value = selected.value.duration_minutes;
  number.value = selected.value.number;
  completed.value = selected.value.completed;
  creating.value = false;
  editing.value = true;
}
function optionalNumber(value: number | null | string) {
  return value === "" || value === null ? null : Number(value);
}
async function saveItem() {
  await perform(async () => {
    const data = {
      title: title.value,
      description: description.value,
      release_year: optionalNumber(year.value),
      duration_minutes: optionalNumber(duration.value),
    };
    if (editing.value && selected.value) {
      const result = await request<{ item: MediaItem }>(
        `/media/${selected.value.id}`,
        "PATCH",
        {
          ...data,
          completed: completed.value,
          version: selected.value.version,
          number: optionalNumber(number.value),
        },
      );
      await select(result.item.id);
    } else {
      const parentId = ["season", "episode"].includes(createKind.value)
        ? selected.value?.id
        : null;
      const result = await request<{ item: MediaItem }>("/media", "POST", {
        ...data,
        kind: createKind.value,
        parent_id: parentId,
        number: optionalNumber(number.value),
      });
      await select(result.item.id);
    }
    await loadItems();
  }, "Media saved.");
}
function formatTime(value: string, zone: string) {
  return new Date(value).toLocaleString(undefined, { timeZone: zone });
}
function operationId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6]! & 15) | 64;
  bytes[8] = (bytes[8]! & 63) | 128;
  const hex = Array.from(bytes, (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
async function saveActivity() {
  if (!selected.value) return;
  const itemId = selected.value.id;
  await perform(async () => {
    if (!pendingActivity.value) {
      pendingActivity.value = {
        request_key: operationId(),
        activity_type: activityType.value,
        started_at: startedAt.value,
        duration_minutes: optionalNumber(sessionDuration.value),
        progress_minutes: optionalNumber(sessionProgress.value),
        note: note.value,
      };
    }
    try {
      await request(
        `/media/${itemId}/activities`,
        "POST",
        pendingActivity.value,
      );
    } catch (cause) {
      if (cause instanceof ApiError && cause.status < 500)
        pendingActivity.value = null;
      throw cause;
    }
    pendingActivity.value = null;
    sessionDuration.value = null;
    sessionProgress.value = null;
    note.value = "";
    await select(itemId);
  }, "Activity recorded.");
}
</script>

<template>
  <section>
    <h1>Media</h1>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <form class="form" @submit.prevent="perform(() => loadItems())">
      <label>Search media <input v-model="search" maxlength="100" /></label>
      <button type="submit" :disabled="busy">Search</button>
    </form>
    <ul>
      <li v-for="item in items" :key="item.id">
        <button
          type="button"
          :disabled="busy || !!pendingActivity"
          @click="perform(() => select(item.id))"
        >
          {{ item.title }} ({{ item.kind }})
        </button>
      </li>
    </ul>
    <button
      v-if="nextPage"
      type="button"
      :disabled="busy"
      @click="perform(() => loadItems(nextPage ?? 1))"
    >
      More media
    </button>
    <button
      v-if="canWrite"
      type="button"
      :disabled="busy || !!pendingActivity"
      @click="prepareCreate('movie')"
    >
      Add media
    </button>

    <section v-if="selected" class="card">
      <button
        v-if="selected.parent_id"
        type="button"
        :disabled="busy || !!pendingActivity"
        @click="perform(() => select(selected!.parent_id!))"
      >
        Back to parent
      </button>
      <h2>{{ selected.title }} ({{ selected.kind }})</h2>
      <p v-if="selected.description">{{ selected.description }}</p>
      <p v-if="selected.release_year">
        Release year: {{ selected.release_year }}
      </p>
      <p>Time spent: {{ totalMinutes }} minutes</p>
      <p v-if="progressMinutes !== null && selected.duration_minutes">
        Progress: {{ progressMinutes }}/{{ selected.duration_minutes }} minutes
        ({{ percent?.toFixed(1) }}%)
      </p>
      <p v-else-if="progressMinutes !== null">
        Progress: {{ progressMinutes }} minutes
      </p>
      <p v-else>
        Progress not recorded<span v-if="selected.duration_minutes"
          >; total duration {{ selected.duration_minutes }} minutes</span
        >.
      </p>
      <p>{{ selected.completed ? "Completed" : "Not completed" }}</p>
      <button
        v-if="canWrite"
        type="button"
        :disabled="busy || !!pendingActivity"
        @click="prepareEdit"
      >
        Edit media or completion
      </button>

      <template v-if="selected.kind === 'series' || selected.kind === 'season'">
        <h3>{{ selected.kind === "series" ? "Seasons" : "Episodes" }}</h3>
        <ul>
          <li v-for="child in children" :key="child.id">
            <button
              type="button"
              :disabled="busy || !!pendingActivity"
              @click="perform(() => select(child.id))"
            >
              {{ child.number ? `${child.number}. ` : "" }}{{ child.title }}
            </button>
          </li>
        </ul>
        <button
          v-if="childNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadChildren(childNext ?? 1))"
        >
          More entries
        </button>
        <button
          v-if="canWrite"
          type="button"
          :disabled="busy || !!pendingActivity"
          @click="
            prepareCreate(selected.kind === 'series' ? 'season' : 'episode')
          "
        >
          Add {{ selected.kind === "series" ? "season" : "episode" }}
        </button>
      </template>

      <RatingPanel kind="media" :target-id="selected.id" />
      <h3>Activity</h3>
      <p v-if="!activities.length">No activity recorded.</p>
      <ul>
        <li v-for="entry in activities" :key="entry.id">
          {{ entry.activity_type }} — {{ entry.duration_minutes }} minutes,
          {{ formatTime(entry.started_at, entry.timezone) }} ({{
            entry.timezone
          }}), member #{{ entry.actor_id
          }}<span v-if="entry.item_id !== selected.id"
            >, episode {{ entry.item_title }}</span
          >
          <span v-if="entry.progress_minutes !== null">
            — position {{ entry.progress_minutes }} minutes</span
          >
          <span v-if="entry.note"> — {{ entry.note }}</span>
        </li>
      </ul>
      <button
        v-if="activityNext"
        type="button"
        :disabled="busy"
        @click="perform(() => loadActivities(activityNext ?? 1))"
      >
        More activity
      </button>
      <form
        v-if="canWrite && activityType"
        class="form"
        @submit.prevent="saveActivity"
      >
        <h4>Record {{ activityType }} session</h4>
        <p v-if="pendingActivity" role="alert">
          The session may have been saved. Retry unchanged to avoid a duplicate.
        </p>
        <fieldset :disabled="busy || !!pendingActivity">
          <label
            >Start time ({{ currentUser?.timezone }})
            <input v-model="startedAt" type="datetime-local" required
          /></label>
          <label
            >Session duration (minutes)
            <input
              v-model.number="sessionDuration"
              type="number"
              min="1"
              max="10000000"
              required
          /></label>
          <label
            >Progress position (minutes, optional)
            <input
              v-model.number="sessionProgress"
              type="number"
              min="0"
              max="10000000"
          /></label>
          <label
            >Session note <textarea v-model="note" maxlength="2000" />
          </label>
        </fieldset>
        <button type="submit" :disabled="busy">
          {{ pendingActivity ? "Retry session" : "Save session" }}
        </button>
      </form>
      <p v-else-if="!activityType">Record TV activity on an episode.</p>
    </section>

    <form
      v-if="canWrite && (creating || editing)"
      class="form card"
      @submit.prevent="saveItem"
    >
      <h2>{{ editing ? "Edit media" : `Add ${createKind}` }}</h2>
      <label v-if="creating && !['season', 'episode'].includes(createKind)"
        >Media type
        <select v-model="createKind">
          <option value="movie">Movie</option>
          <option value="series">Series</option>
          <option value="book">Book</option>
          <option value="game">Game</option>
        </select>
      </label>
      <label>Title <input v-model="title" maxlength="200" required /></label>
      <label
        v-if="
          (creating && ['season', 'episode'].includes(createKind)) ||
          (editing && selected && ['season', 'episode'].includes(selected.kind))
        "
        >Number (optional)
        <input v-model.number="number" type="number" min="1" max="1000000"
      /></label>
      <label
        >Description (optional)
        <textarea v-model="description" maxlength="2000" />
      </label>
      <label
        >Release year (optional)
        <input v-model.number="year" type="number" min="1" max="9999"
      /></label>
      <label
        >Total duration (minutes, optional)
        <input v-model.number="duration" type="number" min="1" max="10000000"
      /></label>
      <label v-if="editing"
        ><input v-model="completed" type="checkbox" /> Completed manually</label
      >
      <p v-if="editing && selected?.kind === 'movie'">
        Mark a movie completed only after watching it from start to finish.
      </p>
      <button type="submit" :disabled="busy">Save media</button>
      <button
        type="button"
        :disabled="busy"
        @click="
          creating = false;
          editing = false;
        "
      >
        Cancel
      </button>
    </form>
  </section>
</template>
