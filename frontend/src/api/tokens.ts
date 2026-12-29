import { apiRequest } from './client';

/** What a personal token lets an outside app do, on the external API only. */
export type TokenScope = 'practice' | 'progress:read' | 'spend';
export const TOKEN_SCOPES: readonly TokenScope[] = ['practice', 'progress:read', 'spend'];

export type PersonalToken = {
  id: string;
  name: string;
  app: string;
  scopes: TokenScope[];
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
};

/** `password`: the account's own, asked again before a key is made. */
export type NewToken = { password: string; name: string; app: string; scopes: TokenScope[]; days: number | null };

export async function listTokens(): Promise<PersonalToken[]> {
  return (await apiRequest<{ tokens: PersonalToken[] }>('/tokens')).tokens;
}

/** The token and its key, which the server never shows again. */
export function createToken(token: NewToken): Promise<{ token: PersonalToken; secret: string }> {
  return apiRequest('/tokens', { method: 'POST', body: token });
}

export function revokeToken(id: string): Promise<void> {
  return apiRequest(`/tokens/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

/**
 * An outside app waiting to be connected by its code (docs/ext-api.md,
 * "Connecting a game"). `expires_at`: when the code runs out.
 */
export type ConnectRequest = { app: string; name: string; scopes: TokenScope[]; expires_at: string };

const connectPath = (code: string) => `/tokens/connect/${encodeURIComponent(code)}`;

/** `code`: as `normalizeUserCode` writes it. */
export function getConnectRequest(code: string): Promise<ConnectRequest> {
  return apiRequest(connectPath(code));
}

/** Makes the app its token. `scopes` may leave some of the request's out, never add one. */
export function approveConnect(code: string, password: string, scopes: TokenScope[]): Promise<void> {
  return apiRequest(connectPath(code), { method: 'POST', body: { password, scopes } });
}

export function denyConnect(code: string): Promise<void> {
  return apiRequest(connectPath(code), { method: 'DELETE' });
}
