import { ref } from "vue";
import { ApiError, request, type User } from "../services/api";

export const currentUser = ref<User | null>(null);
export const authError = ref("");
let initialized = false;

export async function refreshUser(): Promise<void> {
  try {
    const result = await request<{ user: User }>("/auth/me");
    currentUser.value = result.user;
    authError.value = "";
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      currentUser.value = null;
    } else {
      throw error;
    }
  }
  initialized = true;
}

export async function ensureUser(): Promise<void> {
  if (!initialized) await refreshUser();
}

export async function signIn(path: "login" | "register", data: object): Promise<void> {
  const result = await request<{ user: User }>(`/auth/${path}`, "POST", data);
  currentUser.value = result.user;
  authError.value = "";
  initialized = true;
}

export async function signOut(): Promise<void> {
  await request("/auth/logout", "POST");
  currentUser.value = null;
}
