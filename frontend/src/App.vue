<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { currentUser, signOut } from "./stores/auth";

const router = useRouter();
const error = ref("");
async function logout() {
  error.value = "";
  try {
    await signOut();
    await router.push("/login");
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "Logout failed.";
  }
}
</script>

<template>
  <div class="app-shell">
    <nav class="nav-bar" aria-label="Primary navigation">
      <RouterLink class="brand" to="/">Shopperboy</RouterLink>
      <div v-if="currentUser" class="nav-links">
        <RouterLink to="/">Dashboard</RouterLink>
        <RouterLink to="/money">Money</RouterLink>
        <RouterLink to="/shopping">Shopping</RouterLink>
        <RouterLink to="/receipts">Receipts</RouterLink>
        <RouterLink to="/inventory">Inventory</RouterLink>
        <RouterLink to="/recipes">Recipes</RouterLink>
        <RouterLink to="/media">Media</RouterLink>
        <RouterLink to="/catalog">Catalog and ratings</RouterLink>
        <RouterLink to="/analysis">Analysis</RouterLink>
        <RouterLink to="/settings">Settings</RouterLink>
        <button type="button" class="nav-button" @click="logout">
          Log out
        </button>
      </div>
    </nav>
    <main>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <RouterView />
    </main>
  </div>
</template>
