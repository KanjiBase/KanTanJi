/** Values for a message's `{name}` placeholders. */
export type TranslateVars = Record<string, string | number>;

/**
 * Fills a message's `{name}` placeholders. One left without a value stays as
 * written, so a missing value shows up instead of vanishing.
 *
 * Its own module, without React, so the API client and the check scripts can
 * translate too.
 */
export function formatMessage(template: string, vars?: TranslateVars): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in vars ? String(vars[name]) : match,
  );
}
