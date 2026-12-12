<script setup lang="ts">
import { onMounted, ref } from "vue";
import {
  request,
  type AdminUser,
  type Invitation,
  type User,
} from "../services/api";
import { currentUser, refreshUser } from "../stores/auth";

const members = ref<User[]>([]);
const invitations = ref<Invitation[]>([]);
const admins = ref<AdminUser[]>([]);
const nextPage = ref<number | null>(null);
const inviteUsername = ref("");
const timezone = ref(currentUser.value?.timezone ?? "UTC");
const choices = ref<Record<number, string>>({});
const paymentChoices = ref<Record<number, string>>({});
const mealChoices = ref<Record<number, Record<string, string>>>({});
const error = ref("");
const message = ref("");
const loading = ref(false);

async function load() {
  const [household, pending] = await Promise.all([
    request<{ members: User[] }>("/household"),
    request<{ invitations: Invitation[] }>("/household/invitations"),
  ]);
  members.value = household.members;
  invitations.value = pending.invitations;
  if (currentUser.value?.is_main_admin) await loadAdmins(1);
}

async function loadAdmins(page: number) {
  const result = await request<{
    users: AdminUser[];
    next_page: number | null;
  }>(`/admin/users?page=${page}`);
  admins.value = page === 1 ? result.users : [...admins.value, ...result.users];
  nextPage.value = result.next_page;
}

async function perform(action: () => Promise<void>, success: string) {
  error.value = "";
  message.value = "";
  loading.value = true;
  try {
    await action();
    message.value = success;
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "The request failed.";
  } finally {
    loading.value = false;
  }
}

onMounted(() => perform(load, ""));

async function changeRole(member: User, event: Event) {
  if (!(event.target instanceof HTMLSelectElement)) return;
  const role = event.target.value;
  await perform(async () => {
    await request(`/household/members/${member.id}`, "PATCH", { role });
    await refreshUser();
    await load();
  }, "Role updated.");
  if (event.target instanceof HTMLSelectElement) {
    event.target.value =
      members.value.find((item) => item.id === member.id)?.role ?? member.role;
  }
}

async function accept(invitation: Invitation) {
  await perform(async () => {
    await request(`/household/invitations/${invitation.id}/accept`, "POST", {
      household_name_from: choices.value[invitation.id],
      default_payment_from: paymentChoices.value[invitation.id],
      meal_choices: mealChoices.value[invitation.id] ?? {},
      expected_meal_conflicts: invitation.meal_conflicts,
    });
    await refreshUser();
    await load();
  }, "Households merged.");
}

async function saveTimezone() {
  await perform(async () => {
    await request("/account", "PATCH", { timezone: timezone.value });
    await refreshUser();
  }, "Timezone updated.");
}

async function sendInvitation() {
  await perform(async () => {
    await request("/household/invitations", "POST", {
      username: inviteUsername.value,
    });
    inviteUsername.value = "";
    await load();
  }, "Invitation sent.");
}

async function toggleAdmin(user: AdminUser) {
  await perform(async () => {
    await request(`/admin/users/${user.id}`, "PATCH", {
      is_admin: !user.is_admin,
    });
    await loadAdmins(1);
  }, "Admin status updated.");
}

async function loadMore() {
  if (nextPage.value !== null) {
    const page = nextPage.value;
    await perform(() => loadAdmins(page), "");
  }
}
</script>

<template>
  <section>
    <h1>Account and household</h1>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <div class="settings-grid">
      <article class="card">
        <h2>Account</h2>
        <p>Signed in as {{ currentUser?.username }}.</p>
        <form class="form" @submit.prevent="saveTimezone">
          <label>Timezone (IANA) <input v-model="timezone" required /></label>
          <button type="submit" :disabled="loading">Save timezone</button>
        </form>
      </article>
      <article class="card">
        <h2>Household: {{ currentUser?.household.name }}</h2>
        <p>Your role: {{ currentUser?.role }}</p>
        <ul class="plain-list">
          <li v-for="member in members" :key="member.id">
            <label>
              {{ member.username }}
              <select
                :value="member.role"
                :disabled="loading || currentUser?.role !== 'read-and-write'"
                @change="changeRole(member, $event)"
              >
                <option value="read-and-write">Read and write</option>
                <option value="read-only">Read only</option>
              </select>
            </label>
          </li>
        </ul>
      </article>
      <article class="card">
        <h2>Household invitations</h2>
        <p>
          Inviting another household requests a merge. It takes effect only
          after a member of that household accepts.
        </p>
        <form
          v-if="currentUser?.role === 'read-and-write'"
          class="form"
          @submit.prevent="sendInvitation"
        >
          <label
            >Member username <input v-model="inviteUsername" required
          /></label>
          <button type="submit" :disabled="loading">Invite household</button>
        </form>
        <p v-if="!invitations.length">No pending invitations.</p>
        <div
          v-for="invitation in invitations"
          :key="invitation.id"
          class="invitation"
        >
          <p>
            {{ invitation.source.name }} → {{ invitation.target.name }} (invited
            by {{ invitation.created_by }})
          </p>
          <form
            v-if="
              invitation.target.id === currentUser?.household.id &&
              currentUser.role === 'read-and-write'
            "
            class="form"
            @submit.prevent="accept(invitation)"
          >
            <label>
              Household name after merge
              <select v-model="choices[invitation.id]" required>
                <option disabled value="">Choose a name</option>
                <option value="source">{{ invitation.source.name }}</option>
                <option value="target">{{ invitation.target.name }}</option>
              </select>
            </label>
            <label v-if="invitation.needs_default_choice">
              Default payment method after merge
              <select v-model="paymentChoices[invitation.id]" required>
                <option disabled value="">Choose a household's default</option>
                <option value="source">{{ invitation.source.name }}</option>
                <option value="target">{{ invitation.target.name }}</option>
              </select>
            </label>
            <p v-if="invitation.meal_conflicts.length">
              Choose the active calendar entry for each conflict. The other
              entry and any cooking history remain archived.
            </p>
            <label
              v-for="conflict in invitation.meal_conflicts"
              :key="conflict.date"
            >
              Meal on {{ conflict.date }}
              <select
                v-model="(mealChoices[invitation.id] ??= {})[conflict.date]"
                required
              >
                <option disabled value="">Choose a household</option>
                <option value="source">
                  {{ invitation.source.name }}: {{ conflict.source_recipe }},
                  {{ conflict.source_people }} people ({{
                    conflict.source_cooked ? "cooked" : "planned"
                  }})
                </option>
                <option value="target">
                  {{ invitation.target.name }}: {{ conflict.target_recipe }},
                  {{ conflict.target_people }} people ({{
                    conflict.target_cooked ? "cooked" : "planned"
                  }})
                </option>
              </select>
            </label>
            <button
              type="submit"
              :disabled="
                loading ||
                !choices[invitation.id] ||
                (invitation.needs_default_choice &&
                  !paymentChoices[invitation.id]) ||
                invitation.meal_conflicts.some(
                  (conflict) => !mealChoices[invitation.id]?.[conflict.date],
                )
              "
            >
              Accept and merge
            </button>
          </form>
        </div>
      </article>
      <article v-if="currentUser?.is_main_admin" class="card">
        <h2>Application administrators</h2>
        <p>Admin access does not grant access to other households.</p>
        <ul class="plain-list">
          <li v-for="user in admins" :key="user.id">
            {{ user.username }}
            <span v-if="user.is_main_admin">(main-admin)</span>
            <button
              v-else
              type="button"
              :disabled="loading"
              @click="toggleAdmin(user)"
            >
              {{ user.is_admin ? "Revoke admin" : "Grant admin" }}
            </button>
          </li>
        </ul>
        <button
          v-if="nextPage"
          type="button"
          :disabled="loading"
          @click="loadMore"
        >
          Load more
        </button>
      </article>
    </div>
  </section>
</template>
