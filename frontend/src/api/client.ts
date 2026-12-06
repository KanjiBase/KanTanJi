import { API_BASE_URL } from '../config/env';

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }

  get isNetworkError(): boolean {
    return this.status === 0;
  }
}

/**
 * The auth context registers a getter here so every request picks up the
 * current token without each API module having to know about auth state.
 */
let tokenProvider: () => string | null = () => null;

export function setAuthTokenProvider(provider: () => string | null): void {
  tokenProvider = provider;
}

/**
 * The network context registers here so it learns whether the backend is
 * actually reachable. A radio-level signal cannot tell us that: the device can
 * have full signal while the server is down or its LAN address has moved.
 */
export type NetworkReporter = {
  onNetworkFailure: () => void;
  onSuccess: () => void;
};

let networkReporter: NetworkReporter | null = null;

export function setNetworkReporter(reporter: NetworkReporter | null): void {
  networkReporter = reporter;
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  signal?: AbortSignal;
};

async function extractErrorMessage(response: Response): Promise<string> {
  try {
    const payload = await response.json();
    const detail = payload?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      return detail.map((item: any) => item?.msg ?? String(item)).join(', ');
    }
  } catch {
    // fall through to the generic message
  }
  return `Request failed with status ${response.status}.`;
}

async function send(
  path: string,
  options: RequestOptions,
  extraHeaders: Record<string, string> = {},
): Promise<Response> {
  const { method = 'GET', body, signal } = options;
  const headers: Record<string, string> = { Accept: 'application/json', ...extraHeaders };

  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const token = tokenProvider();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    // An abort is us cancelling, not the network failing — it must not be
    // reported as a connectivity problem.
    if ((error as Error)?.name === 'AbortError') throw error;
    networkReporter?.onNetworkFailure();
    throw new ApiError(`Cannot reach the server at ${API_BASE_URL}.`, 0);
  }

  // We got an HTTP response, so the backend is reachable even if it said no.
  networkReporter?.onSuccess();
  return response;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await send(path, options);
  if (!response.ok) {
    throw new ApiError(await extractErrorMessage(response), response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export type Conditional<T> =
  | { changed: false; etag: string | null }
  | { changed: true; data: T; etag: string | null };

/**
 * A GET that asks "has this changed since the copy I have?".
 *
 * Sends `If-None-Match` with the ETag of the local copy; the server answers an
 * empty 304 when nothing changed. That is how a sync re-checks every downloaded
 * deck over mobile data without downloading any of them again.
 */
export async function apiConditionalGet<T>(
  path: string,
  etag: string | null,
  signal?: AbortSignal,
): Promise<Conditional<T>> {
  const response = await send(path, { signal }, etag ? { 'If-None-Match': etag } : {});
  const fresh = response.headers.get('etag');
  if (response.status === 304) return { changed: false, etag: fresh ?? etag };
  if (!response.ok) {
    throw new ApiError(await extractErrorMessage(response), response.status);
  }
  return { changed: true, data: (await response.json()) as T, etag: fresh };
}
