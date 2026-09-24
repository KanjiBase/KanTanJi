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
