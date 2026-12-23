/** What the file dialog offers; the server decides by what is in the file. */
export const HANDOUT_TYPES = '.pdf,.png,.jpg,.jpeg,.gif,.webp,.mp3,.m4a,.ogg,.wav,.docx,.xlsx,.pptx';

/** `340 kB`, `1.4 MB`. */
export function sizeOf(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} kB`;
  const megabytes = bytes / (1024 * 1024);
  return `${megabytes < 10 ? Math.round(megabytes * 10) / 10 : Math.round(megabytes)} MB`;
}
