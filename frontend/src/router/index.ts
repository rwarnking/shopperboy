import { createRouter, createWebHistory } from "vue-router";
import { authError, currentUser, ensureUser } from "../stores/auth";
import DashboardView from "../views/DashboardView.vue";
import PlaceholderView from "../views/PlaceholderView.vue";
import AuthView from "../views/AuthView.vue";
import SettingsView from "../views/SettingsView.vue";
import CatalogView from "../views/CatalogView.vue";
import MoneyView from "../views/MoneyView.vue";
import ShoppingView from "../views/ShoppingView.vue";
import InventoryView from "../views/InventoryView.vue";
import RecipesView from "../views/RecipesView.vue";
import ReceiptsView from "../views/ReceiptsView.vue";
import MediaView from "../views/MediaView.vue";

const placeholder = (title: string) => ({
  component: PlaceholderView,
  props: { title },
});

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", name: "login", component: AuthView },
    { path: "/register", name: "register", component: AuthView },
    { path: "/", name: "dashboard", component: DashboardView },
    { path: "/money", name: "money", component: MoneyView },
    { path: "/shopping", name: "shopping", component: ShoppingView },
    { path: "/receipts", name: "receipts", component: ReceiptsView },
    { path: "/inventory", name: "inventory", component: InventoryView },
    { path: "/recipes", name: "recipes", component: RecipesView },
    { path: "/media", name: "media", component: MediaView },
    { path: "/catalog", name: "catalog", component: CatalogView },
    { path: "/ratings", redirect: "/catalog" },
    { path: "/analysis", name: "analysis", ...placeholder("Analysis") },
    { path: "/settings", name: "settings", component: SettingsView },
  ],
});

router.beforeEach(async (to) => {
  try {
    await ensureUser();
  } catch (error) {
    authError.value =
      error instanceof Error ? error.message : "The API is unavailable.";
    if (to.name !== "login") return { name: "login" };
    return;
  }
  const publicPage = to.name === "login" || to.name === "register";
  if (!currentUser.value && !publicPage) return { name: "login" };
  if (currentUser.value && publicPage) return { name: "dashboard" };
});

export default router;
