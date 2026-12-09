export type Role = "admin" | "manager" | "member";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  workspace_id: number;
}

export interface DigestTask {
  id: number;
  title: string;
  owner: string | null;
  owner_email: string | null;
  due_date: string | null;
  days_overdue: number | null;
}

export interface DigestProject {
  id: number;
  name: string;
  status: "green" | "amber" | "red" | "no_data";
  score: number | null;
  overdue_count: number;
  overdue: DigestTask[];
  upcoming: DigestTask[];
  high_risks: string[];
  top_signals: string[];
}

export interface Digest {
  as_of: string;
  overdue_total: number;
  projects: DigestProject[];
  text: string;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const REFRESH_PATH = "/api/v1/auth/refresh";

// The access token lives in memory only. The refresh cookie is httpOnly and handled by the browser.
let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;

function messageFrom(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      if (first && typeof first.msg === "string") return first.msg;
    }
  }
  return fallback;
}

async function readBody(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  return fetch(path, { ...init, headers });
}

// Shared, so two callers at once never use the same one-time refresh cookie twice.
export function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = fetch(REFRESH_PATH, { method: "POST" })
      .then(async (response) => {
        if (!response.ok) {
          accessToken = null;
          return false;
        }
        accessToken = ((await response.json()) as { access_token: string }).access_token;
        return true;
      })
      .catch(() => false)
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response = await send(path, init);
  if (response.status === 401 && path !== REFRESH_PATH && (await refreshSession())) {
    response = await send(path, init);
  }
  if (!response.ok) {
    throw new ApiError(response.status, messageFrom(await readBody(response), "Something went wrong."));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function login(portal: Role, email: string, password: string): Promise<User> {
  const response = await fetch(`/api/v1/auth/login/${portal}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) {
    const fallback =
      response.status === 401
        ? "That email or password is not right for this portal."
        : response.status === 429
          ? "Too many attempts. Wait a minute and try again."
          : "Could not sign in.";
    const body = await readBody(response);
    throw new ApiError(response.status, response.status === 422 ? messageFrom(body, fallback) : fallback);
  }
  accessToken = ((await response.json()) as { access_token: string }).access_token;
  return api<User>("/api/v1/auth/me");
}

export async function logout(): Promise<void> {
  await fetch("/api/v1/auth/logout", { method: "POST" }).catch(() => undefined);
  accessToken = null;
}

export async function restoreSession(): Promise<User | null> {
  if (!(await refreshSession())) return null;
  return api<User>("/api/v1/auth/me");
}

