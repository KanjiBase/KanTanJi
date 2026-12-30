import { Platform } from 'react-native';

import { pickOnDevice } from './devicePicker';

/** Choosing a file, in a browser and in the app. */

export type PickedFile = {
  name: string;
  text: string;
};

/** Whether `pickFile` works here: it gives a browser's `File`, for a class's handouts. */
export const canPickFiles: boolean = Platform.OS === 'web';

/**
 * Bytes to text, for files that did not necessarily come out as UTF-8.
 *
 * Excel's "CSV UTF-8" writes UTF-8 with a byte-order mark; its plain "CSV"
 * writes the system code page: Shift_JIS on a Japanese Windows, windows-1250
 * on a Czech one. Strict UTF-8 is tried first, since it fails loudly on
 * anything else; then Shift_JIS, which fails on most Czech text; and
 * windows-1250 last, which accepts any bytes.
 */
export function decodeText(bytes: Uint8Array): string {
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder('utf-16le').decode(bytes);
  if (bytes[0] === 0xfe && bytes[1] === 0xff) return new TextDecoder('utf-16be').decode(bytes);
  for (const encoding of ['utf-8', 'shift_jis']) {
    try {
      return new TextDecoder(encoding, { fatal: true }).decode(bytes);
    } catch {
      // Not this one.
    }
  }
  return new TextDecoder('windows-1250').decode(bytes);
}

/** The browser's dialog for one file; null when it is dismissed, and where there is none. */
export function pickFile(accept: string): Promise<File | null> {
  if (!canPickFiles || typeof document === 'undefined') return Promise.resolve(null);

  return new Promise<File | null>((resolve) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = accept;
    input.style.display = 'none';
    const finish = (file: File | null) => {
      input.remove();
      resolve(file);
    };
    input.addEventListener('change', () => finish(input.files?.[0] ?? null));
    // Dismissing the dialog fires `cancel`, not `change`. Without this the
    // promise would never settle and the screen would sit on "reading…".
    input.addEventListener('cancel', () => finish(null));
    document.body.appendChild(input);
    input.click();
  });
}

/** A file to upload or read, from the browser's dialog or the phone's. */
export type ChosenFile = { name: string; file: File };

export async function pickAnyFile(accept: string): Promise<ChosenFile | null> {
  if (Platform.OS !== 'web') return pickOnDevice();
  const file = await pickFile(accept);
  return file && { name: file.name, file };
}

export async function pickTextFile(accept = '.json,application/json'): Promise<PickedFile | null> {
  const picked = await pickAnyFile(accept);
  return picked && { name: picked.name, text: decodeText(new Uint8Array(await picked.file.arrayBuffer())) };
}
