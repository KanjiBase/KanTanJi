import type { TokenResponse, User } from '../types';
import { apiRequest } from './client';

export function login(username: string, password: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/login', {
    method: 'POST',
    body: { username, password },
  });
}

export function register(
  username: string,
  password: string,
  displayName?: string,
  role: 'student' | 'teacher' = 'student',
): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/register', {
    method: 'POST',
    body: { username, password, display_name: displayName || null, role },
  });
}

export function fetchCurrentUser(): Promise<User> {
  return apiRequest<User>('/auth/me');
}

/** Rename what other people see. The username itself is not editable. */
export function updateDisplayName(displayName: string): Promise<User> {
  return apiRequest<User>('/auth/me', {
    method: 'PATCH',
    body: { display_name: displayName },
  });
}

/**
 * Replace the password. Returns a fresh token — the old one is not revoked
 * (these are stateless JWTs), but the caller should not keep using a token
 * older than the credential it was issued against.
 */
/**
 * Delete your own account, confirmed with your password. Irreversible:
 * everything the account owns goes with it, and its token stops working.
 */
export function deleteAccount(password: string): Promise<void> {
  return apiRequest<void>('/auth/me', { method: 'DELETE', body: { password } });
}

export function changePassword(
  currentPassword: string,
  newPassword: string,
): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/password', {
    method: 'POST',
    body: { current_password: currentPassword, new_password: newPassword },
  });
}
