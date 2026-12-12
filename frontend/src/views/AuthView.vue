<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { authError, signIn } from "../stores/auth";

const route = useRoute();
const router = useRouter();
const registering = computed(() => route.name === "register");
const username = ref("");
const password = ref("");
const householdName = ref("");
const timezone = ref(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
const error = ref("");
const busy = ref(false);

async function submit() {
  error.value = "";
  busy.value = true;
  try {
    await signIn(registering.value ? "register" : "login", {
      username: username.value,
      password: password.value,
      ...(registering.value
        ? { household_name: householdName.value, timezone: timezone.value }
        : {}),
    });
    await router.push("/");
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "Authentication failed.";
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section class="narrow">
    <h1>{{ registering ? "Create account" : "Log in" }}</h1>
    <form class="card form" @submit.prevent="submit">
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <p v-else-if="authError" role="alert" class="error">{{ authError }}</p>
      <label
        >Username <input v-model="username" required autocomplete="username"
      /></label>
      <label>
        Password
        <input
          v-model="password"
          type="password"
          required
          :autocomplete="registering ? 'new-password' : 'current-password'"
        />
      </label>
      <template v-if="registering">
        <label
          >Household name
          <input v-model="householdName" required maxlength="100"
        /></label>
        <label
          >Timezone (IANA)
          <input v-model="timezone" required placeholder="Europe/Berlin"
        /></label>
        <p>Use at least 12 characters for your password.</p>
      </template>
      <button type="submit" :disabled="busy">
        {{ registering ? "Create account" : "Log in" }}
      </button>
      <RouterLink :to="registering ? '/login' : '/register'">
        {{
          registering ? "Already have an account? Log in" : "Create an account"
        }}
      </RouterLink>
    </form>
  </section>
</template>
