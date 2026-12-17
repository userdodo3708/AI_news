export type AuthRole = "admin" | "editor" | "viewer";

export type AuthUser = {
  id: number;
  email: string;
  display_name?: string | null;
  role: AuthRole;
  is_active: boolean;
  created_at?: string | null;
};

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  refresh_expires_in: number;
  user: AuthUser;
};

const ACCESS_KEY = "airadar_access_token";
const REFRESH_KEY = "airadar_refresh_token";
const USER_KEY = "airadar_user";
export const AUTH_CHANGED_EVENT = "airadar-auth-changed";

function hasWindow(): boolean {
  return typeof window !== "undefined";
}

export function getAccessToken(): string | null {
  return hasWindow() ? window.localStorage.getItem(ACCESS_KEY) : null;
}

export function getRefreshToken(): string | null {
  return hasWindow() ? window.localStorage.getItem(REFRESH_KEY) : null;
}

export function getStoredUser(): AuthUser | null {
  if (!hasWindow()) return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function saveAuthSession(session: TokenResponse): void {
  if (!hasWindow()) return;
  window.localStorage.setItem(ACCESS_KEY, session.access_token);
  window.localStorage.setItem(REFRESH_KEY, session.refresh_token);
  window.localStorage.setItem(USER_KEY, JSON.stringify(session.user));
  window.dispatchEvent(new Event(AUTH_CHANGED_EVENT));
}

export function clearAuthSession(): void {
  if (!hasWindow()) return;
  window.localStorage.removeItem(ACCESS_KEY);
  window.localStorage.removeItem(REFRESH_KEY);
  window.localStorage.removeItem(USER_KEY);
  window.dispatchEvent(new Event(AUTH_CHANGED_EVENT));
}

export function roleLabel(role: AuthRole | string): string {
  if (role === "admin") return "管理员";
  if (role === "editor") return "编辑";
  if (role === "viewer") return "只读";
  return role;
}
