export const linkOk = (url: string) => /^https?:\/\//i.test(url);

/** What is typed as a link: with `https://` when it was left out. */
export function linkOf(typed: string): string | null {
  const url = typed.trim();
  if (!url) return null;
  return linkOk(url) || /^[a-z][a-z0-9+.-]*:/i.test(url) ? url : `https://${url}`;
}
