import { createRouter, createWebHistory } from "vue-router";
import DashboardView from "../views/DashboardView.vue";
import PlaceholderView from "../views/PlaceholderView.vue";

const placeholder = (title: string) => ({
  component: PlaceholderView,
  props: { title },
});

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "dashboard", component: DashboardView },
    { path: "/money", name: "money", ...placeholder("Money") },
    { path: "/shopping", name: "shopping", ...placeholder("Shopping") },
    { path: "/recipes", name: "recipes", ...placeholder("Recipes") },
    { path: "/media", name: "media", ...placeholder("Media") },
    { path: "/ratings", name: "ratings", ...placeholder("Ratings") },
    { path: "/analysis", name: "analysis", ...placeholder("Analysis") },
    { path: "/settings", name: "settings", ...placeholder("Settings") },
  ],
});
