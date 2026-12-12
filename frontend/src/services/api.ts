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

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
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
  const result = await response.json();
  if (!response.ok) {
    throw new ApiError(result.error?.message ?? "The request failed.", response.status);
  }
  return result as T;
}

export function getInfo(): Promise<ApiInfo> {
  return request<ApiInfo>("/info");
}
