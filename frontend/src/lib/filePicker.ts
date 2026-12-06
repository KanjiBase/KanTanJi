import { Platform } from 'react-native';

/**
 * Reading a text file the user chose.
 *
 * Only the browser gets a real picker. Doing the same on native would mean two
 * new dependencies (`expo-document-picker` to choose the file and
 * `expo-file-system` to read it) plus a rebuild of the native app, so the import
 * screen offers a paste box there instead — which works everywhere, including in
 * the browser when dragging a file around is inconvenient.
 */

export type PickedFile = {
  name: string;
  text: string;
};

/** True where `pickTextFile` can actually open a dialog. */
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

export function pickTextFile(accept = '.json,application/json'): Promise<PickedFile | null> {
  if (!canPickFiles || typeof document === 'undefined') return Promise.resolve(null);

  return new Promise<PickedFile | null>((resolve, reject) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = accept;
    input.style.display = 'none';

    const finish = (result: PickedFile | null) => {
      input.remove();
      resolve(result);
    };

    input.addEventListener('change', () => {
      const file = input.files?.[0];
      if (!file) {
        finish(null);
        return;
      }
      file
        .arrayBuffer()
        .then((buffer) => finish({ name: file.name, text: decodeText(new Uint8Array(buffer)) }))
        .catch((error) => {
          input.remove();
          reject(error);
        });
    });

    // Dismissing the dialog fires `cancel`, not `change`. Without this the
    // promise would never settle and the screen would sit on "reading…".
    input.addEventListener('cancel', () => finish(null));

    document.body.appendChild(input);
    input.click();
  });
}
