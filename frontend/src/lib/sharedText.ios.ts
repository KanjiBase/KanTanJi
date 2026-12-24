import { clearSharedPayloads, getSharedPayloads } from 'expo-sharing';

/** Text the share extension left for the app; taken once. */
export function takeSharedText(): string | null {
  const text = getSharedPayloads().find((one) => one.shareType === 'text')?.value.trim();
  if (!text) return null;
  clearSharedPayloads();
  return text;
}
