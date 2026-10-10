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
        .text()
        .then((text) => finish({ name: file.name, text }))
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
