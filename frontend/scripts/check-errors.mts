/**
 * Checks how a server's 422 ("this request does not fit") is worded for the
 * user, in English and Czech.
 *
 * The payloads were recorded from the app's own request schemas
 * (FastAPI 0.121, Pydantic 2.13), with `input` left out.
 *
 *   npm run check:errors        # no server needed
 */

import { cs } from '../src/i18n/cs.ts';
import { en, type TranslationKey } from '../src/i18n/en.ts';
import { formatMessage } from '../src/i18n/format.ts';
import {
  BY_TYPE,
  describeIssues,
  englishTranslate,
  FIELD_LABELS,
  OVERRIDES,
  type Translate,
  type ValidationIssue,
} from '../src/lib/apiErrors.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}
function same(actual: unknown, expected: unknown, label: string): void {
  const ok = actual === expected;
  check(ok, ok ? label : `${label}\n          got:      ${String(actual)}\n          expected: ${String(expected)}`);
}

const english: Translate = (key, vars) => formatMessage(en[key] ?? key, vars);
const czech: Translate = (key, vars) => formatMessage(cs[key] ?? en[key] ?? key, vars);

const PAYLOADS: Record<string, ValidationIssue[]> = {
  register_short: [
    { type: 'string_too_short', loc: ['body', 'username'], msg: 'String should have at least 3 characters', ctx: { min_length: 3 } },
    { type: 'string_too_short', loc: ['body', 'password'], msg: 'String should have at least 8 characters', ctx: { min_length: 8 } },
  ],
  register_admin: [
    { type: 'value_error', loc: ['body', 'role'], msg: 'Value error, You cannot register as an administrator.', ctx: { error: {} } },
  ],
  register_missing: [{ type: 'missing', loc: ['body', 'password'], msg: 'Field required' }],
  register_long_password: [
    { type: 'string_too_long', loc: ['body', 'password'], msg: 'String should have at most 128 characters', ctx: { max_length: 128 } },
  ],
  password_short: [
    { type: 'string_too_short', loc: ['body', 'new_password'], msg: 'String should have at least 8 characters', ctx: { min_length: 8 } },
  ],
  custom_title_long: [
    { type: 'string_too_long', loc: ['body', 'title'], msg: 'String should have at most 64 characters', ctx: { max_length: 64 } },
  ],
  custom_title_empty: [
    { type: 'string_too_short', loc: ['body', 'title'], msg: 'String should have at least 1 character', ctx: { min_length: 1 } },
  ],
  import_slug: [
    { type: 'string_pattern_mismatch', loc: ['body', 'slug'], msg: "String should match pattern '^[A-Za-z0-9._-]+$'", ctx: { pattern: '^[A-Za-z0-9._-]+$' } },
  ],
  join_short: [
    { type: 'string_too_short', loc: ['body', 'join_code'], msg: 'String should have at least 4 characters', ctx: { min_length: 4 } },
  ],
  assign_count: [
    { type: 'missing', loc: ['body', 'kind'], msg: 'Field required' },
    { type: 'less_than_equal', loc: ['body', 'question_count'], msg: 'Input should be less than or equal to 50', ctx: { le: 50 } },
  ],
  not_json: [
    { type: 'json_invalid', loc: ['body', 1], msg: 'JSON decode error', ctx: { error: 'Expecting property name enclosed in double quotes' } },
  ],
};

console.log('\nthe password example, and its neighbours');
same(describeIssues(PAYLOADS.password_short, english), 'Your password needs at least 8 characters.', 'a short new password (en)');
same(describeIssues(PAYLOADS.password_short, czech), 'Heslo musí mít alespoň 8 znaků.', 'a short new password (cs)');
same(
  describeIssues(PAYLOADS.register_short, english),
  'A username needs at least 3 characters. Your password needs at least 8 characters.',
  'signing up with both too short: one sentence each',
);
same(
  describeIssues(PAYLOADS.register_short, czech),
  'Uživatelské jméno je příliš krátké: počet znaků musí být alespoň 3. Heslo musí mít alespoň 8 znaků.',
  'the same in Czech',
);
same(describeIssues(PAYLOADS.register_long_password, english), 'A password can be at most 128 characters long.', 'a password too long');
same(describeIssues(PAYLOADS.register_missing, english), 'Password is missing.', 'a field left out names it');

console.log('\nany field, by kind of problem');
same(describeIssues(PAYLOADS.custom_title_long, english), 'Name can be at most 64 characters long.', 'a deck name too long');
same(describeIssues(PAYLOADS.custom_title_long, czech), 'Název: počet znaků může být nejvýše 64.', 'the same in Czech');
same(describeIssues(PAYLOADS.custom_title_empty, english), 'Name cannot be empty.', 'at least one character is "cannot be empty"');
same(describeIssues(PAYLOADS.custom_title_empty, czech), 'Vyplňte prosím: Název.', 'the same in Czech');
same(
  describeIssues(PAYLOADS.assign_count, english),
  'This field is missing. Number of questions must be at most 50.',
  'an unlisted field is "This field"; a number limit uses the number',
);
same(
  describeIssues(PAYLOADS.import_slug, english),
  'A library address can only use letters, digits, dots, dashes and underscores.',
  'the slug pattern has its own message',
);
same(
  describeIssues(PAYLOADS.join_short, czech),
  'Tohle nevypadá jako kód třídy. Ověřte si ho u vyučujícího.',
  'a join code of the wrong length (cs)',
);

console.log("\nthe server's own words, where we have nothing better");
same(describeIssues(PAYLOADS.register_admin, english), 'You cannot register as an administrator.', 'our own validator: "Value error, " is dropped');
same(describeIssues(PAYLOADS.register_admin, czech), 'You cannot register as an administrator.', '…and it stays as the server wrote it');
same(describeIssues(PAYLOADS.not_json, english), 'JSON decode error', 'a kind we do not know keeps the server sentence');

console.log('\nshapes');
same(describeIssues('Deck not found.', english), null, 'a plain sentence is not a list of problems');
same(describeIssues([], english), null, 'an empty list says nothing');
same(describeIssues(undefined, english), null, 'nor does no detail');
same(
  describeIssues([...PAYLOADS.password_short, ...PAYLOADS.password_short], english),
  'Your password needs at least 8 characters.',
  'the same sentence twice is said once',
);
same(describeIssues(['odd'], english), 'odd', 'an item that is not an object is shown as it is');
same(englishTranslate('errors.status', { status: 502 }), 'Request failed with status 502.', 'the English default translates');

console.log('\nthe tables');
const named = [...Object.values(FIELD_LABELS), ...Object.values(OVERRIDES), ...Object.values(BY_TYPE)] as TranslationKey[];
check(
  named.every((key) => key in en && key in cs),
  'every key the tables name is in both dictionaries',
);
// Every kind, with the numbers it comes with, in both languages: no {placeholder} left unfilled.
const SAMPLE_CTX: Record<string, Record<string, unknown>> = {
  string_too_short: { min_length: 3 },
  string_too_long: { max_length: 64 },
  too_short: { min_length: 2 },
  too_long: { max_length: 50 },
  greater_than_equal: { ge: 1 },
  greater_than: { gt: 0 },
  less_than_equal: { le: 100 },
  less_than: { lt: 10 },
};
const issues: ValidationIssue[] = [
  ...Object.keys(BY_TYPE).map((type) => ({ type, loc: ['body', 'points'], msg: 'server', ctx: SAMPLE_CTX[type] ?? {} })),
  ...Object.keys(OVERRIDES).map((key) => {
    const [field, type] = key.split(':');
    return { type, loc: ['body', field], msg: 'server', ctx: SAMPLE_CTX[type] ?? {} };
  }),
];
for (const [name, t] of [['en', english], ['cs', czech]] as const) {
  const unfilled = issues.filter((issue) => /\{\w+\}/.test(describeIssues([issue], t) ?? ''));
  check(unfilled.length === 0, `${name}: every kind fills its placeholders ${unfilled.map((i) => i.type).join(', ')}`);
}
const untranslated = (Object.keys(en) as TranslationKey[]).filter(
  (key) => key.startsWith('errors.') && key !== 'errors.field.text' && cs[key] === en[key],
);
check(untranslated.length === 0, `every errors.* message has Czech of its own ${untranslated.join(', ')}`);

console.log(failures ? `\n${failures} FAILED` : '\nall error-message checks passed');
process.exit(failures ? 1 : 0);
