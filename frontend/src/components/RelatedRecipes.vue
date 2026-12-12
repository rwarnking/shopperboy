<script setup lang="ts">
import { onMounted, ref } from "vue";
import { request, type Recipe } from "../services/api";

const props = defineProps<{ productId: number }>();
const recipes = ref<Recipe[]>([]);
const nextPage = ref<number | null>(null);
const error = ref("");
const busy = ref(false);

async function load(page = 1) {
  busy.value = true;
  error.value = "";
  try {
    const result = await request<{
      recipes: Recipe[];
      next_page: number | null;
    }>(`/recipes?product_id=${props.productId}&page=${page}`);
    recipes.value =
      page === 1 ? result.recipes : [...recipes.value, ...result.recipes];
    nextPage.value = result.next_page;
  } catch (cause) {
    error.value =
      cause instanceof Error
        ? cause.message
        : "Could not load related recipes.";
  } finally {
    busy.value = false;
  }
}

onMounted(() => load());
</script>

<template>
  <section>
    <h4>Household recipes</h4>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-else-if="!busy && !recipes.length">No related recipes.</p>
    <ul>
      <li v-for="recipe in recipes" :key="recipe.id">
        <RouterLink :to="{ name: 'recipes', query: { recipe: recipe.id } }">{{
          recipe.name
        }}</RouterLink>
      </li>
    </ul>
    <button
      v-if="nextPage"
      type="button"
      :disabled="busy"
      @click="load(nextPage!)"
    >
      More recipes
    </button>
  </section>
</template>
