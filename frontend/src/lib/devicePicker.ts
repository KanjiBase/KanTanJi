import { getDocumentAsync } from 'expo-document-picker';
import { File as DeviceFile } from 'expo-file-system';

import type { ChosenFile } from './filePicker';

/**
 * The phone's own dialog for a file, any kind: Android has no type for Anki's
 * exports, and one it does not know cannot be chosen when types are asked for.
 */
export async function pickOnDevice(): Promise<ChosenFile | null> {
  const picked = await getDocumentAsync({ type: '*/*', copyToCacheDirectory: true });
  if (picked.canceled) return null;
  // The copy has a name of its own. It reads and uploads as a browser's file does (`fetch` is Expo's here).
  const [{ name, uri }] = picked.assets;
  return { name, file: new DeviceFile(uri) as unknown as File };
}
