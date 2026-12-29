import * as Clipboard from 'expo-clipboard';
import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import { createToken, listTokens, revokeToken, type PersonalToken, type TokenScope } from '../api/tokens';
import { useNetwork } from '../context/NetworkContext';
import { useI18n, type TranslationKey } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Checkbox from './Checkbox';
import Dialog from './Dialog';
import OptionRow from './OptionRow';
import TextField from './TextField';
import { connectProblem } from './connectCode';
import { SCOPE_KEYS, scopesLabel } from './tokenScopes';

type Access = 'all' | 'practice' | 'read';
const ACCESS: Record<Access, { scopes: TokenScope[]; labelKey: TranslationKey }> = {
  all: { scopes: ['practice', 'progress:read'], labelKey: 'tokens.accessAll' },
  practice: { scopes: ['practice'], labelKey: 'tokens.accessPractice' },
  read: { scopes: ['progress:read'], labelKey: 'tokens.accessRead' },
};

type Lasting = '30' | '90' | '365' | 'never';
const LASTING: { value: Lasting; labelKey: TranslationKey }[] = [
  { value: '30', labelKey: 'tokens.days30' },
  { value: '90', labelKey: 'tokens.days90' },
  { value: '365', labelKey: 'tokens.days365' },
  { value: 'never', labelKey: 'tokens.untilRevoked' },
];

/** What the app is called in what it records: lower case, digits, dashes. */
function appSlug(name: string): string {
  return name
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 32);
}

/**
 * Keys outside apps (a game on a computer, a script) act for the account
 * with. Games inside KanTanJi need none: they talk to the device itself.
 */
export default function AppTokens() {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const { isOnline } = useNetwork();
  const [tokens, setTokens] = useState<PersonalToken[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [access, setAccess] = useState<Access>('all');
  const [spend, setSpend] = useState(false);
  const [lasting, setLasting] = useState<Lasting>('90');
  const [busy, setBusy] = useState(false);
  //-- The key of the token just made: shown once, here, and never again.
  const [secret, setSecret] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const failed = useCallback(
    (err: unknown) => setError(err instanceof ApiError ? err.message : t('common.unknownError')),
    [t],
  );

  const refresh = useCallback(async () => {
    try {
      setTokens(await listTokens());
    } catch (err) {
      failed(err);
    }
  }, [failed]);
  useEffect(() => {
    if (isOnline) void refresh();
  }, [isOnline, refresh]);

  const create = async () => {
    setError(null);
    setPasswordError(null);
    setBusy(true);
    try {
      const made = await createToken({
        password,
        name: name.trim(),
        app: appSlug(name) || 'app',
        scopes: spend ? [...ACCESS[access].scopes, 'spend'] : ACCESS[access].scopes,
        days: lasting === 'never' ? null : Number(lasting),
      });
      setCreating(false);
      setCopied(false);
      setSecret(made.secret);
      await refresh();
    } catch (err) {
      // Making a token checks the password as approving a connect does: a wrong one is 403.
      if (err instanceof ApiError && connectProblem('approve', err.status) === 'wrongPassword') {
        setPasswordError(t('connect.wrongPassword'));
      } else {
        failed(err);
      }
    } finally {
      setBusy(false);
    }
  };

  const revoke = async (id: string) => {
    setError(null);
    try {
      await revokeToken(id);
      await refresh();
    } catch (err) {
      failed(err);
    }
  };

  const when = (iso: string) => new Date(iso).toLocaleDateString(language === 'cs' ? 'cs-CZ' : 'en-GB');

  return (
    <View style={styles.section}>
      <Text style={[styles.title, { color: palette.text }]}>{t('tokens.title')}</Text>
      <Text style={[styles.muted, { color: palette.textMuted }]}>{t('tokens.intro')}</Text>
      {error && !creating ? <Banner tone="error">{error}</Banner> : null}

      {(tokens ?? []).map((token) => (
        <View key={token.id} style={[styles.row, { borderColor: palette.border }]}>
          <View style={styles.rowText}>
            <Text style={[styles.name, { color: palette.text }]}>{token.name}</Text>
            <Text style={[styles.meta, { color: palette.text }]}>{scopesLabel(token.scopes, t)}</Text>
            <Text style={[styles.meta, { color: palette.textMuted }]}>
              {token.expires_at ? t('tokens.expires', { date: when(token.expires_at) }) : t('tokens.untilRevoked')}
              {' · '}
              {token.last_used_at ? t('tokens.lastUsed', { date: when(token.last_used_at) }) : t('tokens.neverUsed')}
            </Text>
          </View>
          <Button label={t('tokens.revoke')} variant="ghost" size="sm" online onPress={() => void revoke(token.id)} />
        </View>
      ))}
      {tokens !== null && tokens.length === 0 ? (
        <Text style={[styles.meta, { color: palette.textMuted }]}>{t('tokens.none')}</Text>
      ) : null}

      <View style={styles.actions}>
        <Button
          label={t('tokens.create')}
          variant="secondary"
          online
          onPress={() => {
            setError(null);
            setPasswordError(null);
            setName('');
            setPassword('');
            setAccess('all');
            setSpend(false);
            setLasting('90');
            setCreating(true);
          }}
        />
      </View>

      <Dialog
        visible={creating}
        title={t('tokens.create')}
        subtitle={t('tokens.createHint')}
        onClose={() => setCreating(false)}
        footer={
          <>
            <Button label={t('common.cancel')} variant="secondary" onPress={() => setCreating(false)} style={styles.dialogAction} />
            <Button
              label={t('tokens.createConfirm')}
              onPress={create}
              loading={busy}
              online
              disabled={!name.trim() || !password}
              style={styles.dialogAction}
            />
          </>
        }
      >
        {error ? <Banner tone="error">{error}</Banner> : null}
        <TextField
          label={t('tokens.name')}
          value={name}
          onChangeText={setName}
          placeholder={t('tokens.namePlaceholder')}
          editable={!busy}
          maxLength={80}
        />
        <TextField
          label={t('tokens.password')}
          value={password}
          onChangeText={(text) => {
            setPassword(text);
            setPasswordError(null);
          }}
          errorText={passwordError}
          secureTextEntry
          autoCapitalize="none"
          editable={!busy}
        />
        <Text style={[styles.subheading, { color: palette.textMuted }]}>{t('tokens.access')}</Text>
        <OptionRow<Access>
          selected={access}
          onSelect={setAccess}
          choices={(Object.keys(ACCESS) as Access[]).map((value) => ({ value, label: t(ACCESS[value].labelKey) }))}
        />
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: spend }}
          disabled={busy}
          onPress={() => setSpend((on) => !on)}
          style={styles.check}
        >
          <Checkbox state={spend ? 'checked' : 'unchecked'} />
          <Text style={[styles.checkLabel, { color: palette.text }]}>{t(SCOPE_KEYS.spend)}</Text>
        </Pressable>
        <Text style={[styles.subheading, { color: palette.textMuted }]}>{t('tokens.lasts')}</Text>
        <OptionRow<Lasting>
          selected={lasting}
          onSelect={setLasting}
          choices={LASTING.map((item) => ({ value: item.value, label: t(item.labelKey) }))}
        />
      </Dialog>

      <Dialog
        visible={secret !== null}
        title={t('tokens.madeTitle')}
        subtitle={t('tokens.madeHint')}
        onClose={() => setSecret(null)}
        footer={
          <>
            <Button
              label={copied ? t('tokens.copied') : t('tokens.copy')}
              variant="secondary"
              onPress={() => {
                if (secret) void Clipboard.setStringAsync(secret).then(() => setCopied(true));
              }}
              style={styles.dialogAction}
            />
            <Button label={t('common.close')} onPress={() => setSecret(null)} style={styles.dialogAction} />
          </>
        }
      >
        <Text selectable style={[styles.secret, { color: palette.text, backgroundColor: palette.surfaceAlt }]}>
          {secret}
        </Text>
      </Dialog>
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.lg },
  title: { fontSize: 20, fontWeight: '700' },
  muted: { fontSize: 15, lineHeight: 22 },
  subheading: { fontSize: 12, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  rowText: { flex: 1, gap: 2 },
  name: { fontSize: 16, fontWeight: '600' },
  meta: { fontSize: 13 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  dialogAction: { flexGrow: 1, flexBasis: 120 },
  check: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  checkLabel: { fontSize: 15, flexShrink: 1 },
  secret: { fontFamily: 'monospace', fontSize: 14, padding: spacing.md, borderRadius: radius.md },
});
