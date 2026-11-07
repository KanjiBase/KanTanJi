// Thin fetch wrapper. Signed-in users send a bearer token; everyone sends a
// random browser token (X-KB-Client) so anonymous proposals can be grouped and
// edited later from the same browser.

// The UI is served under the data server's mount point (vite `base`, "/db/"),
// and so is the API.
export const BASE = `${import.meta.env.BASE_URL}api/v1`;

/** Absolute URL of an API path, e.g. for <img src>. */
export const apiUrl = (path: string) => `${BASE}${path}`;

const TOKEN_KEY = "kb.token";
const CLIENT_KEY = "kb.client";
const NAME_KEY = "kb.name";

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function getToken(): string | null {
  return storage()?.getItem(TOKEN_KEY) ?? null;
}

export function setToken(token: string | null) {
  const s = storage();
  if (!s) return;
  if (token) s.setItem(TOKEN_KEY, token);
  else s.removeItem(TOKEN_KEY);
}

export function clientToken(): string {
  const s = storage();
  let token = s?.getItem(CLIENT_KEY);
  if (!token) {
    token = crypto.randomUUID();
    s?.setItem(CLIENT_KEY, token);
  }
  return token;
}

export function getGuestName(): string {
  return storage()?.getItem(NAME_KEY) ?? "";
}

export function setGuestName(name: string) {
  storage()?.setItem(NAME_KEY, name);
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public details?: unknown,
  ) {
    super(message);
  }
}

function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg ?? String(d)).join("; ");
  }
  return `Request failed (${status}).`;
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  headers.set("X-KB-Client", clientToken());
  const name = getGuestName();
  if (name) headers.set("X-KB-Name", encodeURIComponent(name));
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  const response = await fetch(`${BASE}${path}`, { ...init, headers, body });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let data;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch (error) {
    // Unhandled server errors answer in plain text, not JSON.
    if (response.ok) throw error;
  }
  if (!response.ok) {
    if (response.status === 401 && token) setToken(null);
    throw new ApiError(response.status, errorMessage(data, response.status), data?.details);
  }
  return data as T;
}

export const get = <T>(path: string) => api<T>(path);
export const post = <T>(path: string, json?: unknown) => api<T>(path, { method: "POST", json: json ?? {} });
export const put = <T>(path: string, json?: unknown) => api<T>(path, { method: "PUT", json });
export const patch = <T>(path: string, json?: unknown) => api<T>(path, { method: "PATCH", json });
export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });

export function query(params: Record<string, string | number | boolean | string[] | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => search.append(key, v));
    else search.set(key, String(value));
  }
  const s = search.toString();
  return s ? `?${s}` : "";
}
