import type { ChosenFile } from './filePicker';

/** Never asked for in a browser, which has a dialog of its own (`pickFile`). */
export const pickOnDevice = (): Promise<ChosenFile | null> => Promise.resolve(null);
