import { en, type TranslationKey } from '../i18n/en';
import { formatMessage, type TranslateVars } from '../i18n/format';

/**
 * A server's "this request does not fit" (HTTP 422), in words for the user.
 *
 * FastAPI checks every request against its schema before our own code runs:
 * `Field(min_length=8)` on a password, `le=50` on a question count. What it
 * sends back is a list of problems, each with its kind (`type`), the field
 * (`loc`), the numbers (`ctx`) and an English sentence (`msg`) that never names
 * the field: "String should have at least 8 characters". This turns each one
 * into a sentence from the app's own dictionaries, in the app's language, with
 * the numbers the server gave, so the limits live in one place.
 *
 * How to change a message: the wording is in `i18n/en.ts` and `i18n/cs.ts`
 * (the `errors.*` keys). The three tables below say which message fits which
 * field and kind of problem.
 */

/** Translates a key, as `useI18n().t` does. */
export type Translate = (key: TranslationKey, vars?: TranslateVars) => string;

/** English: before the app's language is known, and in scripts. */
export const englishTranslate: Translate = (key, vars) => formatMessage(en[key] ?? key, vars);

/** One problem FastAPI found in a request. */
export type ValidationIssue = {
  type?: string;
  loc?: (string | number)[];
  msg?: string;
  ctx?: Record<string, unknown>;
};

// --- Edit here ---------------------------------------------------------------

/**
 * What a request's field is called in a message, by the field's name in the
 * schema (`backend/app/schemas/*.py`). A field not listed is "This field".
 */
export const FIELD_LABELS: Record<string, TranslationKey> = {
  username: 'errors.field.username',
  password: 'errors.field.password',
  new_password: 'errors.field.newPassword',
  current_password: 'errors.field.currentPassword',
  display_name: 'errors.field.displayName',
  // A class's and a lesson's name; a deck's, a test's and a homework's title.
  name: 'errors.field.name',
  title: 'errors.field.name',
  join_code: 'errors.field.joinCode',
  prompt: 'errors.field.prompt',
  text: 'errors.field.text',
  points: 'errors.field.points',
  question_count: 'errors.field.questionCount',
  choice_count: 'errors.field.choiceCount',
  min_pass_rate: 'errors.field.passRate',
  slug: 'errors.field.slug',
};

/**
 * A message of its own for one field and one kind of problem, keyed
 * `field:type`. Checked first.
 */
export const OVERRIDES: Record<string, TranslationKey> = {
  'password:string_too_short': 'errors.passwordTooShort',
  'new_password:string_too_short': 'errors.passwordTooShort',
  'password:string_too_long': 'errors.passwordTooLong',
  'new_password:string_too_long': 'errors.passwordTooLong',
  'username:string_too_short': 'errors.usernameTooShort',
  'username:string_too_long': 'errors.usernameTooLong',
  'join_code:string_too_short': 'errors.joinCode',
  'join_code:string_too_long': 'errors.joinCode',
  'slug:string_pattern_mismatch': 'errors.slugPattern',
};

/**
 * The message for each kind of problem, for any field. A kind not listed keeps
 * the server's own sentence. (The kinds are Pydantic's error types.)
 */
export const BY_TYPE: Record<string, TranslationKey> = {
  string_too_short: 'errors.tooShort',
  string_too_long: 'errors.tooLong',
  too_short: 'errors.tooFew',
  too_long: 'errors.tooMany',
  missing: 'errors.missing',
  greater_than_equal: 'errors.atLeast',
  greater_than: 'errors.above',
  less_than_equal: 'errors.atMost',
  less_than: 'errors.below',
  string_pattern_mismatch: 'errors.pattern',
  enum: 'errors.choice',
  literal_error: 'errors.choice',
  int_parsing: 'errors.notWholeNumber',
  int_type: 'errors.notWholeNumber',
  int_from_float: 'errors.notWholeNumber',
  float_parsing: 'errors.notNumber',
  float_type: 'errors.notNumber',
};

// -----------------------------------------------------------------------------

/** Our own validators' text arrives behind one of these. */
const OWN_TEXT = /^(Value error|Assertion failed), /;

/** The field a problem is about: the last name in its location, if any. */
function fieldOf(issue: ValidationIssue): string | null {
  const names = (issue.loc ?? []).filter((part): part is string => typeof part === 'string');
  const last = names[names.length - 1];
  // `["body"]` is the request as a whole, not a field.
  return last && !(names.length === 1 && last === 'body') ? last : null;
}

/** One problem, as a sentence. */
export function describeIssue(issue: ValidationIssue, t: Translate): string {
  const type = issue.type ?? '';
  const field = fieldOf(issue);
  const ctx = issue.ctx ?? {};
  const vars: TranslateVars = {
    field: t(field && FIELD_LABELS[field] ? FIELD_LABELS[field] : 'errors.field.unknown'),
  };
  // The numbers, under the names the messages use.
  const min = ctx.min_length;
  const max = ctx.max_length;
  const limit = ctx.ge ?? ctx.gt ?? ctx.le ?? ctx.lt;
  if (typeof min === 'number') vars.min = min;
  if (typeof max === 'number') vars.max = max;
  if (typeof limit === 'number' || typeof limit === 'string') vars.limit = limit;

  const own = field ? OVERRIDES[`${field}:${type}`] : undefined;
  if (own) return t(own, vars);
  // "At least one character" is "cannot be empty".
  if ((type === 'string_too_short' || type === 'too_short') && min === 1) return t('errors.empty', vars);
  const general = BY_TYPE[type];
  if (general) return t(general, vars);
  const said = issue.msg ?? '';
  if (type === 'value_error' || type === 'assertion_error') return said.replace(OWN_TEXT, '');
  return said || t('common.unknownError');
}

/**
 * FastAPI's list of problems as one message: a sentence each, without
 * repeats. Null when `detail` is not such a list.
 */
export function describeIssues(detail: unknown, t: Translate): string | null {
  if (!Array.isArray(detail) || detail.length === 0) return null;
  const sentences = detail.map((item) =>
    item && typeof item === 'object' ? describeIssue(item as ValidationIssue, t) : String(item),
  );
  return [...new Set(sentences.filter(Boolean))].join(' ');
}
