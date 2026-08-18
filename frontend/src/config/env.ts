import { NativeModules, Platform } from 'react-native';

const BACKEND_PORT = 8000;
/** Ports the Expo dev server uses; anything else means we are served by nginx. */
const DEV_SERVER_PORTS = ['8081', '19006'];

function fromEnvironment(): string | undefined {
  // Inlined by Metro at build time. Set it in docker-compose or an .env file to
  // point a build at a non-default backend.
  const value = process.env.EXPO_PUBLIC_API_URL;
  return value && value.length > 0 ? value : undefined;
}

function webOrigin(): string {
  if (typeof window === 'undefined') return `http://localhost:${BACKEND_PORT}`;
  const { protocol, hostname, port, origin } = window.location;
  // `expo start --web` serves the app on 8081 while the API lives on 8000.
  // In the Docker image nginx serves both from the same origin.
  if (DEV_SERVER_PORTS.includes(port)) return `${protocol}//${hostname}:${BACKEND_PORT}`;
  return origin;
}

function nativeOrigin(): string {
  // Derive the LAN address of the machine running the dev server from the JS
  // bundle URL, so a phone on the same Wi-Fi reaches the backend without any
  // hard-coded IP address.
  const scriptURL: string | undefined = NativeModules?.SourceCode?.scriptURL;
  const host = scriptURL?.split('://')[1]?.split('/')[0]?.split(':')[0];
  return `http://${host || 'localhost'}:${BACKEND_PORT}`;
}

export const API_ORIGIN = (
  fromEnvironment() ?? (Platform.OS === 'web' ? webOrigin() : nativeOrigin())
).replace(/\/+$/, '');

export const API_BASE_URL = `${API_ORIGIN}/api/v1`;
