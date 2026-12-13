export interface User {
  id: number;
  username: string;
  timezone: string;
  role: "read-only" | "read-and-write";
  is_admin: boolean;
  is_main_admin: boolean;
  household: { id: number; name: string };
}

export interface Invitation {
  id: number;
  source: { id: number; name: string };
  target: { id: number; name: string };
  created_by: string;
  status: string;
  created_at: string;
  needs_default_choice: boolean;
  meal_conflicts: {
    date: string;
    source_recipe: string;
    target_recipe: string;
    source_cooked: boolean;
    target_cooked: boolean;
    source_meal_id: number;
    source_version: number;
    source_people: number;
    target_meal_id: number;
    target_version: number;
    target_people: number;
  }[];
}

export interface AdminUser {
  id: number;
  username: string;
  is_admin: boolean;
  is_main_admin: boolean;
}

export interface ApiInfo {
  name: string;
  version: string;
  api: string;
}

export interface Category {
  id: number;
  name: string;
  active: boolean;
  merged_into_id: number | null;
}

export interface GroceryItem {
  id: number;
  name: string;
  category: Category;
  version: number;
}

export interface Product {
  id: number;
  name: string;
  item: GroceryItem;
  brand: string | null;
  variant: string | null;
  package_info: string | null;
  version: number;
}

export interface Proposal {
  id: number;
  proposer_id: number;
  kind: "item" | "product";
  operation: "create" | "update";
  target_id: number | null;
  data: Record<string, string | number | null>;
  status: "pending" | "accepted" | "rejected";
  resolved_id: number | null;
}

export interface RatingEntry {
  value: number;
  comment: string | null;
  created_at: string;
  created_timezone: string;
  modified_at: string;
  modified_timezone: string;
}

export interface MoneyAccount {
  id: number;
  version: number;
  name: string;
  kind: "bank" | "credit" | "cash";
  opening_amount: string;
  opening_date: string;
  opening_timezone: string;
  balance: string | null;
}

export interface MoneyCategory {
  id: number;
  name: string;
}

export interface MoneyTransaction {
  id: number;
  version: number;
  kind: "income" | "expense";
  account_id: number;
  account: string;
  category_id: number;
  category: string;
  amount: string;
  date: string;
  time: string | null;
  timezone: string;
  description: string;
  source: string;
  created_at: string;
  modified_at: string;
  recurring_rule_id: number | null;
}

export interface RecurringRule {
  id: number;
  version: number;
  owner_id: number;
  owner_timezone: string;
  account_id: number;
  category_id: number;
  kind: "income" | "expense";
  name: string;
  amount: string;
  frequency: "weekly" | "monthly" | "yearly";
  day: number;
  month: number;
  time: string;
  start_date: string;
  end_date: string | null;
  active: boolean;
  next_slot: string;
}

export interface ShoppingList {
  id: number;
  name: string;
  version: number;
  created_at: string;
  archived: boolean;
}

export interface ShoppingItem {
  id: number;
  list_id: number;
  item_id: number | null;
  product_id: number | null;
  name: string;
  category_id: number;
  category: string;
  quantity: string;
  unit: string;
  note: string | null;
  created_at: string;
  completed_at: string | null;
  archived: boolean;
  version: number;
}

export interface Purchase {
  id: number;
  transaction_id: number;
  product_id: number | null;
  item_id: number | null;
  category_id: number | null;
  shopping_item_id: number | null;
  description: string;
  quantity: string;
  unit: string;
  unit_price: string | null;
  total: string;
  adjustment: string | null;
  date: string;
  time: string | null;
  timezone: string;
  version: number;
}

export interface InventoryEntry {
  id: number;
  item_id: number | null;
  product_id: number | null;
  purchase_id: number | null;
  shopping_item_id: number | null;
  name: string;
  quantity: string;
  unit: string;
  location: string | null;
  acquisition_date: string;
  status: "in_stock" | "depleted";
  version: number;
}

export interface InventoryEvent {
  id: number;
  kind: string;
  quantity: string;
  unit: string;
  note: string | null;
  actor_id: number;
  created_at: string;
  timezone: string;
}

export interface RecipeIngredient {
  id: number;
  item_id: number | null;
  product_id: number | null;
  name: string;
  quantity: string;
  unit: string;
}

export interface MediaItem {
  id: number;
  kind: "movie" | "series" | "season" | "episode" | "book" | "game";
  parent_id: number | null;
  number: number | null;
  title: string;
  description: string | null;
  release_year: number | null;
  duration_minutes: number | null;
  completed: boolean;
  version: number;
  created_at: string;
}

export interface MediaActivity {
  id: number;
  item_id: number;
  item_title: string;
  actor_id: number;
  activity_type: "watch" | "read" | "play";
  started_at: string;
  timezone: string;
  duration_minutes: number;
  progress_minutes: number | null;
  note: string | null;
}

export interface Recipe {
  id: number;
  name: string;
  description: string | null;
  instructions: string;
  servings: number;
  preparation_minutes: number;
  version: number;
  created_at: string;
  updated_at: string;
  ingredients: RecipeIngredient[];
}

export interface Meal {
  id: number;
  recipe_id: number;
  recipe: string;
  date: string;
  people: number;
  version: number;
  cooked_at: string | null;
  archived: boolean;
  snapshot: {
    recipe: Recipe;
    date: string;
    people: number;
    consumption: { entry_id: number; quantity: string; unit: string }[];
  } | null;
}

export interface RecipeRequirement {
  meal_id: number;
  date: string;
  recipe: string;
  ingredient_id: number;
  name: string;
  quantity: string;
  available: string;
  missing: string;
  unit: string;
  planned_entry_id: number | null;
  candidates: InventoryEntry[];
}

export interface RecipeSuggestion {
  key: string;
  recipe: string;
  name: string;
  item_id: number | null;
  product_id: number | null;
  quantity: string;
  unit: string;
}

export interface PriceSummary {
  unit: string;
  purchase_count: number;
  total_spent: string;
  priced_count: number;
  minimum: string | null;
  maximum: string | null;
  average: string | null;
}

export interface MoneyTransfer {
  id: number;
  version: number;
  source_account_id: number;
  destination_account_id: number;
  amount: string;
  date: string;
  time: string | null;
  timezone: string;
  description: string | null;
}

export interface MoneyPeriod {
  start: string;
  end: string;
  has_data: boolean;
  income: string;
  expenses: string;
  savings: string;
  savings_rate: string | null;
}

export interface MoneyComparison {
  period: MoneyPeriod;
  percent_change: Record<"income" | "expenses" | "savings", string | null>;
}

export interface MoneyOverview {
  period: MoneyPeriod;
  previous: MoneyComparison | null;
  year_over_year: MoneyComparison | null;
  balance: string | null;
  accounts: MoneyAccount[];
  series: (MoneyPeriod & { balance: string | null })[];
}

export interface AnalysisFilters {
  start: string;
  end: string;
  user_id: number;
  category_id: number | null;
  minimum_count: number;
  timezone: string;
}

export interface AnalysisOverview {
  filters: AnalysisFilters;
  finance_categories: {
    category: string;
    kind: string;
    amount: string;
    count: number;
  }[];
  grocery_months: { month: string; amount: string; count: number }[];
  grocery_categories: {
    category_id: number | null;
    category: string;
    amount: string;
    count: number;
  }[];
  consumption: { unit: string; quantity: string }[];
  media_activity: { kind: string; sessions: number; minutes: number }[];
  media_ratings: { rating: number; count: number }[];
}

export interface AnalysisProduct {
  id: number;
  name: string;
  purchase_count: number;
  total_spent: string;
  current_rating: number | null;
}

export interface AnalysisRecipe {
  id: number;
  name: string;
  cooked_count: number;
  known_cost_count: number;
  known_cost: string | null;
  current_rating: number | null;
}

export interface DashboardSummary {
  month_start: string;
  through: string;
  timezone: string;
  open_shopping_items: number;
  inventory_entries: number;
  grocery_spending: string | null;
  media_minutes: number | null;
  recent_expenses: { description: string; amount: string; date: string }[];
  recent_media: {
    title: string;
    kind: string;
    minutes: number;
    started_at: string;
    timezone: string;
  }[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function readResponse<T>(response: Response, failure: string): Promise<T> {
  // Gateways and proxies can answer with a non-JSON body.
  const result = (await response.json().catch(() => null)) as
    | (T & { error?: { message?: string } })
    | null;
  if (!response.ok) {
    throw new ApiError(result?.error?.message ?? failure, response.status);
  }
  if (result === null) {
    throw new ApiError("The server returned an unexpected response.", response.status);
  }
  return result;
}

export async function request<T>(
  path: string,
  method = "GET",
  data?: object,
): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET") {
    const csrf = await request<{ csrf_token: string }>("/auth/csrf");
    headers["X-CSRF-Token"] = csrf.csrf_token;
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  return readResponse<T>(response, "The request failed.");
}

export async function uploadReceipt<T>(file: File): Promise<T> {
  const csrf = await request<{ csrf_token: string }>("/auth/csrf");
  const response = await fetch("/api/v1/receipts/extract", {
    method: "POST",
    headers: {
      "X-CSRF-Token": csrf.csrf_token,
      "Content-Type": file.type || "application/octet-stream",
    },
    credentials: "same-origin",
    body: file,
  });
  return readResponse<T>(response, "The upload failed.");
}

export function getInfo(): Promise<ApiInfo> {
  return request<ApiInfo>("/info");
}
