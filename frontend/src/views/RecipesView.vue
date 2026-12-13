<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import {
  request,
  type GroceryItem,
  type Meal,
  type Product,
  type RatingEntry,
  type Recipe,
  type RecipeIngredient,
  type RecipeRequirement,
  type RecipeSuggestion,
  type ShoppingList,
  type User,
} from "../services/api";
import { currentUser } from "../stores/auth";

const route = useRoute();
const units = ["count", "package", "g", "kg", "ml", "l"];
const recipes = ref<Recipe[]>([]);
const recipeNext = ref<number | null>(null);
const meals = ref<Meal[]>([]);
const mealNext = ref<number | null>(null);
const mealRevisions = ref<{ previous: Meal; changed_at: string }[]>([]);
const revisionNext = ref<number | null>(null);
const revisionMeal = ref<number | null>(null);
const groceries = ref<GroceryItem[]>([]);
const groceryNext = ref<number | null>(null);
const products = ref<Product[]>([]);
const productNext = ref<number | null>(null);
const lists = ref<ShoppingList[]>([]);
const listNext = ref<number | null>(null);
const members = ref<User[]>([]);
const selectedRecipe = ref<Recipe | null>(null);
const editingRecipe = ref<Recipe | null>(null);
const name = ref("");
const description = ref("");
const instructions = ref("");
const servings = ref(2);
const preparation = ref(0);
const ingredients = ref<RecipeIngredient[]>([]);
const search = ref("");
const groceryId = ref<number | null>(null);
const productId = ref<number | null>(null);
const ingredientQuantity = ref("1");
const ingredientUnit = ref("count");
const planRecipe = ref<number | null>(null);
const planDate = ref(new Date().toLocaleDateString("en-CA"));
const planPeople = ref(2);
const editingMeal = ref<Meal | null>(null);
const requirements = ref<RecipeRequirement[]>([]);
const cookingMeal = ref<Meal | null>(null);
const selections = ref<Record<number, number | null>>({});
const planning = ref<RecipeRequirement[]>([]);
const suggestions = ref<RecipeSuggestion[]>([]);
const suggestionScope = ref("planned");
const suggestionContext = ref<{
  scope: string;
  recipe_id: number | null;
  people: number;
} | null>(null);
const selectedSuggestions = ref<string[]>([]);
const shoppingListId = ref<number | null>(null);
const ratingUser = ref<number | null>(currentUser.value?.id ?? null);
const ratingValue = ref(5);
const ratingComment = ref("");
const ratingHistory = ref<RatingEntry[]>([]);
const ratingNext = ref<number | null>(null);
const busy = ref(false);
const error = ref("");
const message = ref("");

let pendingPayload = "";
let pendingKey = "";
function operationKey(payload: object): string {
  const serialized = JSON.stringify(payload);
  if (serialized !== pendingPayload) {
    pendingPayload = serialized;
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6]! & 15) | 64;
    bytes[8] = (bytes[8]! & 63) | 128;
    const hex = Array.from(bytes, (byte) =>
      byte.toString(16).padStart(2, "0"),
    ).join("");
    pendingKey = `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  return pendingKey;
}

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

async function loadRecipes(page = 1) {
  const result = await request<{ recipes: Recipe[]; next_page: number | null }>(
    `/recipes?page=${page}`,
  );
  recipes.value =
    page === 1 ? result.recipes : [...recipes.value, ...result.recipes];
  recipeNext.value = result.next_page;
}

async function loadMeals(page = 1) {
  const result = await request<{ meals: Meal[]; next_page: number | null }>(
    `/recipes/meals?include_archived=1&page=${page}`,
  );
  meals.value = page === 1 ? result.meals : [...meals.value, ...result.meals];
  mealNext.value = result.next_page;
}

async function loadPlanning() {
  const result = await request<{ requirements: RecipeRequirement[] }>(
    "/recipes/planning",
  );
  planning.value = result.requirements;
}

async function loadMealRevisions(id: number, page = 1) {
  const result = await request<{
    revisions: { previous: Meal; changed_at: string }[];
    next_page: number | null;
  }>(`/recipes/meals/${id}/revisions?page=${page}`);
  revisionMeal.value = id;
  mealRevisions.value =
    page === 1
      ? result.revisions
      : [...mealRevisions.value, ...result.revisions];
  revisionNext.value = result.next_page;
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
  if (groceryId.value === null) {
    products.value = [];
    productNext.value = null;
    return;
  }
  const result = await request<{
    products: Product[];
    next_page: number | null;
  }>(`/catalog/products?item_id=${groceryId.value}&page=${page}`);
  products.value =
    page === 1 ? result.products : [...products.value, ...result.products];
  productNext.value = result.next_page;
}

async function loadLists(page = 1) {
  const result = await request<{
    lists: ShoppingList[];
    next_page: number | null;
  }>(`/shopping/lists?page=${page}`);
  lists.value = page === 1 ? result.lists : [...lists.value, ...result.lists];
  listNext.value = result.next_page;
}

async function loadRatings(page = 1) {
  if (!selectedRecipe.value || ratingUser.value === null) return;
  const result = await request<{
    history: RatingEntry[];
    next_page: number | null;
  }>(
    `/recipes/${selectedRecipe.value.id}/ratings?user_id=${ratingUser.value}&page=${page}`,
  );
  ratingHistory.value =
    page === 1 ? result.history : [...ratingHistory.value, ...result.history];
  ratingNext.value = result.next_page;
}

async function chooseRecipe(recipe: Recipe) {
  selectedRecipe.value = recipe;
  planRecipe.value = recipe.id;
  await loadRatings();
}

onMounted(() =>
  perform(async () => {
    const household = await request<{ members: User[] }>("/household");
    members.value = household.members;
    await Promise.all([
      loadRecipes(),
      loadMeals(),
      loadPlanning(),
      loadGroceries(),
      loadLists(),
    ]);
    if (
      typeof route.query.recipe === "string" &&
      /^\d+$/.test(route.query.recipe)
    ) {
      const result = await request<{ recipe: Recipe }>(
        `/recipes/${route.query.recipe}`,
      );
      await chooseRecipe(result.recipe);
    }
  }),
);

function resetRecipe() {
  editingRecipe.value = null;
  name.value = "";
  description.value = "";
  instructions.value = "";
  servings.value = 2;
  preparation.value = 0;
  ingredients.value = [];
}

function editRecipe() {
  const row = selectedRecipe.value;
  if (!row) return;
  editingRecipe.value = row;
  name.value = row.name;
  description.value = row.description ?? "";
  instructions.value = row.instructions;
  servings.value = row.servings;
  preparation.value = row.preparation_minutes;
  ingredients.value = row.ingredients.map((item) => ({ ...item }));
}

function addIngredient() {
  const grocery = groceries.value.find((row) => row.id === groceryId.value);
  const product = products.value.find((row) => row.id === productId.value);
  if (!grocery) {
    error.value = "Choose a grocery for the ingredient.";
    return;
  }
  ingredients.value.push({
    id: 0,
    item_id: product ? null : grocery.id,
    product_id: product?.id ?? null,
    name: product?.name ?? grocery.name,
    quantity: ingredientQuantity.value,
    unit: ingredientUnit.value,
  });
  error.value = "";
}

async function saveRecipe() {
  const data = {
    name: name.value,
    description: description.value,
    instructions: instructions.value,
    servings: servings.value,
    preparation_minutes: preparation.value,
    ingredients: ingredients.value.map(
      ({ item_id, product_id, quantity, unit }) => ({
        item_id,
        product_id,
        quantity,
        unit,
      }),
    ),
    version: editingRecipe.value?.version,
  };
  await perform(async () => {
    const result = await request<{ recipe: Recipe }>(
      editingRecipe.value ? `/recipes/${editingRecipe.value.id}` : "/recipes",
      editingRecipe.value ? "PATCH" : "POST",
      data,
    );
    await chooseRecipe(result.recipe);
    resetRecipe();
    await Promise.all([loadRecipes(), loadPlanning()]);
  }, "Recipe saved.");
}

function editMeal(meal: Meal) {
  editingMeal.value = meal;
  planRecipe.value = meal.recipe_id;
  planDate.value = meal.date;
  planPeople.value = meal.people;
}

async function saveMeal() {
  const data = {
    recipe_id: planRecipe.value,
    date: planDate.value,
    people: planPeople.value,
    version: editingMeal.value?.version,
  };
  await perform(async () => {
    await request(
      editingMeal.value
        ? `/recipes/meals/${editingMeal.value.id}`
        : "/recipes/meals",
      editingMeal.value ? "PATCH" : "POST",
      data,
    );
    editingMeal.value = null;
    await Promise.all([loadMeals(), loadPlanning()]);
  }, "Meal saved. Planned meals do not consume stock.");
}

async function removeMeal(meal: Meal) {
  await perform(async () => {
    await request(`/recipes/meals/${meal.id}`, "DELETE", {
      version: meal.version,
    });
    await Promise.all([loadMeals(), loadPlanning()]);
  }, "Plan removed.");
}

async function previewCooking(meal: Meal) {
  await perform(async () => {
    const result = await request<{ requirements: RecipeRequirement[] }>(
      `/recipes/meals/${meal.id}/preview`,
    );
    cookingMeal.value = meal;
    requirements.value = result.requirements;
    selections.value = {};
    for (const row of result.requirements) {
      if (row.candidates.length === 1)
        selections.value[row.ingredient_id] = row.candidates[0]!.id;
    }
  });
}

async function cook() {
  const meal = cookingMeal.value;
  if (!meal) return;
  const data = {
    meal_id: meal.id,
    version: meal.version,
    selections: selections.value,
  };
  await perform(async () => {
    await request(`/recipes/meals/${meal.id}/cook`, "POST", {
      version: data.version,
      selections: data.selections,
      request_key: operationKey(data),
    });
    await Promise.all([loadMeals(), loadPlanning()]);
    cookingMeal.value = null;
    pendingPayload = "";
  }, "Cooking recorded and inventory consumed.");
}

async function previewSuggestions() {
  const context = {
    scope: suggestionScope.value,
    recipe_id: selectedRecipe.value?.id ?? null,
    people: planPeople.value,
  };
  await perform(async () => {
    const result = await request<{ suggestions: RecipeSuggestion[] }>(
      "/recipes/suggestions/preview",
      "POST",
      context,
    );
    suggestionContext.value = context;
    suggestions.value = result.suggestions;
    selectedSuggestions.value = result.suggestions.map((row) => row.key);
  });
}

async function commitSuggestions() {
  if (!suggestionContext.value) return;
  const data = {
    ...suggestionContext.value,
    list_id: shoppingListId.value,
    expected: suggestions.value,
    selected: selectedSuggestions.value,
  };
  await perform(async () => {
    await request("/recipes/suggestions/commit", "POST", {
      ...data,
      request_key: operationKey(data),
    });
    pendingPayload = "";
    suggestions.value = [];
    suggestionContext.value = null;
  }, "Selected suggestions added to the shopping list.");
}

async function saveRating() {
  if (!selectedRecipe.value) return;
  await perform(async () => {
    await request(`/recipes/${selectedRecipe.value!.id}/ratings`, "POST", {
      value: ratingValue.value,
      comment: ratingComment.value,
    });
    ratingUser.value = currentUser.value?.id ?? null;
    await loadRatings();
  }, "Rating saved.");
}
</script>

<template>
  <section>
    <h1>Recipes and meal planning</h1>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>

    <h2>Recipes</h2>
    <ul>
      <li v-for="recipe in recipes" :key="recipe.id">
        <button
          type="button"
          :disabled="busy"
          @click="perform(() => chooseRecipe(recipe))"
        >
          {{ recipe.name }}
        </button>
        — {{ recipe.servings }} servings,
        {{ recipe.preparation_minutes }} minutes
      </li>
    </ul>
    <button
      v-if="recipeNext"
      type="button"
      :disabled="busy"
      @click="perform(() => loadRecipes(recipeNext!))"
    >
      More recipes
    </button>
    <article v-if="selectedRecipe">
      <h3>{{ selectedRecipe.name }}</h3>
      <p>{{ selectedRecipe.description }}</p>
      <p>{{ selectedRecipe.instructions }}</p>
      <ul>
        <li v-for="item in selectedRecipe.ingredients" :key="item.id">
          {{ item.name }} — {{ item.quantity }} {{ item.unit }}
        </li>
      </ul>
      <button
        v-if="currentUser?.role === 'read-and-write'"
        type="button"
        @click="editRecipe"
      >
        Edit recipe
      </button>
      <h4>Recipe ratings</h4>
      <label
        >Rating member
        <select v-model="ratingUser" @change="perform(() => loadRatings())">
          <option v-for="member in members" :key="member.id" :value="member.id">
            {{ member.username }}
          </option>
        </select>
      </label>
      <ul>
        <li v-for="entry in ratingHistory" :key="entry.created_at">
          {{ entry.value }}/10 — {{ entry.comment }} ({{ entry.modified_at }})
        </li>
      </ul>
      <button
        v-if="ratingNext"
        type="button"
        :disabled="busy"
        @click="perform(() => loadRatings(ratingNext!))"
      >
        More ratings
      </button>
      <form
        v-if="currentUser?.role === 'read-and-write'"
        @submit.prevent="saveRating"
      >
        <label
          >Your rating
          <input
            v-model.number="ratingValue"
            type="number"
            min="0"
            max="10"
            required
        /></label>
        <label
          >Rating comment <input v-model="ratingComment" maxlength="2000"
        /></label>
        <button :disabled="busy">Save recipe rating</button>
      </form>
    </article>

    <div v-if="currentUser?.role === 'read-and-write'">
      <h2>{{ editingRecipe ? "Edit recipe" : "Create recipe" }}</h2>
      <form @submit.prevent="saveRecipe">
        <label
          >Recipe name <input v-model="name" maxlength="150" required
        /></label>
        <label
          >Description <textarea v-model="description" maxlength="2000" />
        </label>
        <label
          >Instructions
          <textarea v-model="instructions" maxlength="20000" required />
        </label>
        <label
          >Recipe servings
          <input
            v-model.number="servings"
            type="number"
            min="1"
            max="1000000"
            required
        /></label>
        <label
          >Preparation minutes
          <input
            v-model.number="preparation"
            type="number"
            min="0"
            max="1000000"
            required
        /></label>
        <h3>Ingredients</h3>
        <ul>
          <li v-for="(item, index) in ingredients" :key="index">
            {{ item.name }} — {{ item.quantity }} {{ item.unit }}
            <button type="button" @click="ingredients.splice(index, 1)">
              Remove ingredient
            </button>
          </li>
        </ul>
        <button :disabled="busy">Save recipe</button>
        <button v-if="editingRecipe" type="button" @click="resetRecipe">
          Cancel recipe edit
        </button>
      </form>
      <form
        @submit.prevent="
          perform(async () => {
            groceryId = null;
            productId = null;
            products = [];
            await loadGroceries();
          })
        "
      >
        <label>Search groceries <input v-model="search" /></label>
        <button :disabled="busy">Search</button>
      </form>
      <button
        v-if="groceryNext"
        type="button"
        :disabled="busy"
        @click="perform(() => loadGroceries(groceryNext!))"
      >
        More groceries
      </button>
      <form @submit.prevent="addIngredient">
        <label
          >Ingredient grocery
          <select
            v-model="groceryId"
            required
            @change="
              perform(async () => {
                productId = null;
                await loadProducts();
              })
            "
          >
            <option :value="null">Choose a grocery</option>
            <option
              v-for="grocery in groceries"
              :key="grocery.id"
              :value="grocery.id"
            >
              {{ grocery.name }}
            </option>
          </select>
        </label>
        <label
          >Ingredient product (optional)
          <select v-model="productId">
            <option :value="null">General grocery</option>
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
          @click="perform(() => loadProducts(productNext!))"
        >
          More products
        </button>
        <label
          >Ingredient quantity
          <input v-model="ingredientQuantity" required inputmode="decimal"
        /></label>
        <label
          >Ingredient unit
          <select v-model="ingredientUnit">
            <option v-for="unit in units" :key="unit">{{ unit }}</option>
          </select></label
        >
        <button :disabled="busy">Add ingredient</button>
      </form>

      <h2>{{ editingMeal ? "Edit meal" : "Plan a meal" }}</h2>
      <p v-if="editingMeal?.cooked_at">
        Correcting a cooked meal does not change inventory. Adjust stock
        manually if needed.
      </p>
      <form @submit.prevent="saveMeal">
        <label
          >Meal recipe
          <select v-model="planRecipe" required>
            <option :value="null">Choose a recipe</option>
            <option
              v-for="recipe in recipes"
              :key="recipe.id"
              :value="recipe.id"
            >
              {{ recipe.name }}
            </option>
          </select>
        </label>
        <label
          >Meal date <input v-model="planDate" type="date" required
        /></label>
        <label
          >People
          <input
            v-model.number="planPeople"
            type="number"
            min="1"
            max="1000000"
            required
        /></label>
        <button :disabled="busy">Save meal</button>
        <button v-if="editingMeal" type="button" @click="editingMeal = null">
          Cancel meal edit
        </button>
      </form>
    </div>

    <h2>Meal calendar</h2>
    <div class="table-scroll" role="region" aria-label="Meal calendar" tabindex="0">
    <table>
      <thead>
        <tr>
          <th>Date</th>
          <th>Recipe</th>
          <th>People</th>
          <th>Status</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="meal in meals" :key="meal.id">
          <td>{{ meal.date }}</td>
          <td>{{ meal.recipe }}</td>
          <td>{{ meal.people }}</td>
          <td>
            {{
              meal.archived ? "Archived" : meal.cooked_at ? "Cooked" : "Planned"
            }}
            <details v-if="meal.snapshot">
              <summary>Original consumption</summary>
              <p>
                {{ meal.snapshot.recipe.name }} — {{ meal.snapshot.date }},
                {{ meal.snapshot.people }} people
              </p>
              <ul>
                <li
                  v-for="(change, index) in meal.snapshot.consumption"
                  :key="index"
                >
                  Inventory entry {{ change.entry_id }}: {{ change.quantity }}
                  {{ change.unit }}
                </li>
              </ul>
            </details>
            <button
              v-if="meal.cooked_at"
              type="button"
              :disabled="busy"
              @click="perform(() => loadMealRevisions(meal.id))"
            >
              Correction history
            </button>
          </td>
          <td v-if="currentUser?.role === 'read-and-write' && !meal.archived">
            <button type="button" :disabled="busy" @click="editMeal(meal)">
              Edit meal
            </button>
            <button
              v-if="!meal.cooked_at"
              type="button"
              :disabled="busy"
              @click="removeMeal(meal)"
            >
              Remove plan
            </button>
            <button
              v-if="!meal.cooked_at"
              type="button"
              :disabled="busy"
              @click="previewCooking(meal)"
            >
              Review cooking
            </button>
          </td>
          <td v-else></td>
        </tr>
      </tbody>
    </table>
    </div>
    <button
      v-if="mealNext"
      type="button"
      :disabled="busy"
      @click="perform(() => loadMeals(mealNext!))"
    >
      More meals
    </button>
    <div v-if="revisionMeal !== null">
      <h3>Meal correction history</h3>
      <ul>
        <li v-for="revision in mealRevisions" :key="revision.changed_at">
          {{ revision.changed_at }} — previously {{ revision.previous.date }},
          {{ revision.previous.people }} people
        </li>
      </ul>
      <button
        v-if="revisionNext"
        type="button"
        :disabled="busy"
        @click="perform(() => loadMealRevisions(revisionMeal!, revisionNext!))"
      >
        More corrections
      </button>
    </div>

    <div v-if="cookingMeal && currentUser?.role === 'read-and-write'">
      <h3>Review consumption for {{ cookingMeal.recipe }}</h3>
      <p>
        Choose one compatible inventory entry per ingredient. Insufficient stock
        must be corrected before cooking.
      </p>
      <form @submit.prevent="cook">
        <label v-for="row in requirements" :key="row.ingredient_id">
          {{ row.name }}: {{ row.quantity }} {{ row.unit }}
          <select v-model="selections[row.ingredient_id]" required>
            <option :value="null">Choose stock</option>
            <option
              v-for="stock in row.candidates"
              :key="stock.id"
              :value="stock.id"
            >
              {{ stock.name }} — {{ stock.quantity }} {{ stock.unit }} —
              {{ stock.location ?? "no location" }} ({{
                stock.acquisition_date
              }})
            </option>
          </select>
        </label>
        <button :disabled="busy">Record cooking</button>
        <button type="button" @click="cookingMeal = null">
          Cancel cooking
        </button>
      </form>
    </div>

    <h2>Planned stock use</h2>
    <p>
      Earlier planned meals reserve stock first. These estimates do not change
      inventory.
    </p>
    <ul>
      <li v-for="row in planning" :key="`${row.meal_id}:${row.ingredient_id}`">
        {{ row.date }} — {{ row.recipe }}: {{ row.name }}, planned
        {{ row.available }} of {{ row.quantity }} {{ row.unit }}; missing
        {{ row.missing }} {{ row.unit }}
      </li>
    </ul>

    <div v-if="currentUser?.role === 'read-and-write'">
      <h2>Shopping suggestions</h2>
      <label
        >Suggest for
        <select v-model="suggestionScope">
          <option value="planned">All planned meals</option>
          <option value="recipe">Selected recipe</option>
        </select></label
      >
      <button type="button" :disabled="busy" @click="previewSuggestions">
        Review missing ingredients
      </button>
      <div v-if="suggestionContext">
        <p v-if="!suggestions.length">No missing ingredients.</p>
        <form v-else @submit.prevent="commitSuggestions">
          <label v-for="row in suggestions" :key="row.key">
            <input
              v-model="selectedSuggestions"
              type="checkbox"
              :value="row.key"
            />
            {{ row.recipe }} — {{ row.name }}: {{ row.quantity }} {{ row.unit }}
          </label>
          <label
            >Shopping list
            <select v-model="shoppingListId" required>
              <option :value="null">Choose a list</option>
              <option v-for="list in lists" :key="list.id" :value="list.id">
                {{ list.name }}
              </option>
            </select></label
          >
          <button :disabled="busy">Add selected to list</button>
        </form>
        <button
          v-if="listNext"
          type="button"
          :disabled="busy"
          @click="perform(() => loadLists(listNext!))"
        >
          More shopping lists
        </button>
      </div>
    </div>
  </section>
</template>
