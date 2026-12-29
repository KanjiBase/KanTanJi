import React, { useCallback, useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import {
  approveConnect,
  denyConnect,
  getConnectRequest,
  type ConnectRequest,
  type TokenScope,
} from '../api/tokens';
import { useI18n } from '../i18n';
import { radius, spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Checkbox from './Checkbox';
import Dialog from './Dialog';
import TextField from './TextField';
import {
  connectCodeInLink,
  connectProblem,
  formatCodeInput,
  initialScopes,
  isCodeGone,
  isLinkCode,
  normalizeUserCode,
  problemField,
  withCodeInQuery,
  withoutCode,
  type Address,
  type ConnectProblem,
  type ConnectStep,
} from './connectCode';
import { scopeLabel } from './tokenScopes';

const onWeb = Platform.OS === 'web' && typeof window !== 'undefined';

function rewriteAddress(address: Address | null): void {
  if (address) window.history.replaceState(null, '', `${window.location.pathname}${address.search}${address.hash}`);
}

/**
 * The code in the page's address, on the web. One in the hash is moved into
 * the query first, because signing in rewrites the hash and the query
 * outlives it.
 */
export function codeInAddress(): string | null {
  if (!onWeb) return null;
  rewriteAddress(withCodeInQuery({ search: window.location.search, hash: window.location.hash }));
  return connectCodeInLink(window.location.search, window.location.hash);
}

/** Once the request is answered, gone or put aside, a reload must not offer the code again. */
function forgetCodeInAddress(): void {
  if (onWeb) rewriteAddress(withoutCode({ search: window.location.search, hash: window.location.hash }));
}

type Props = {
  /**
   * A code a link brought along. It only fills the field: anyone can send a
   * link, so the learner presses Continue themselves (RFC 8628, 5.4).
   */
  initialCode?: string | null;
  /** The app has its token now, so the list of tokens has one more. */
  onConnected: () => void;
  /** The code the link brought is answered or gone: nothing is left to sign in for. */
  onCodeSpent?: () => void;
};

/**
 * Connecting an outside app (a game on a phone) by the code it shows: the app
 * never sees the password, and the learner sees what it asks for before saying
 * yes (docs/ext-api.md, "Connecting a game").
 */
export default function ConnectApp({ initialCode, onConnected, onCodeSpent }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const [code, setCode] = useState(() => (initialCode ? formatCodeInput(initialCode) : ''));
  const [looking, setLooking] = useState(false);
  //-- Field errors are shown at their field; these Banners hold the rest.
  const [error, setError] = useState<string | null>(null);
  const [codeError, setCodeError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  //-- The request on screen, under the code it was found by.
  const [pending, setPending] = useState<{ code: string; request: ConnectRequest } | null>(null);
  const [chosen, setChosen] = useState<TokenScope[]>([]);
  const [password, setPassword] = useState('');
  const [deciding, setDeciding] = useState<'approve' | 'deny' | null>(null);
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  const refusal = useCallback(
    (step: ConnectStep, err: unknown): { problem: ConnectProblem | null; message: string } => {
      if (!(err instanceof ApiError)) return { problem: null, message: t('common.unknownError') };
      const problem = connectProblem(step, err.status);
      return { problem, message: problem ? t(`connect.${problem}`) : err.message };
    },
    [t],
  );

  const lookUp = useCallback(
    async (text: string) => {
      setError(null);
      setCodeError(null);
      setNotice(null);
      const normalized = normalizeUserCode(text);
      if (!normalized) {
        setCodeError(t('connect.codeShape'));
        return;
      }
      setLooking(true);
      try {
        const request = await getConnectRequest(normalized);
        setPending({ code: normalized, request });
        setChosen(initialScopes(request.scopes, isLinkCode(normalized, initialCode)));
        setPassword('');
        setDialogError(null);
        setPasswordError(null);
      } catch (err) {
        const { problem, message } = refusal('lookup', err);
        if (isCodeGone(problem)) {
          forgetCodeInAddress();
          if (isLinkCode(normalized, initialCode)) onCodeSpent?.();
        }
        if (problemField(problem) === 'code') setCodeError(message);
        else setError(message);
      } finally {
        setLooking(false);
      }
    },
    [refusal, initialCode, onCodeSpent, t],
  );

  const close = () => {
    setPending(null);
    forgetCodeInAddress();
  };

  const decide = async (choice: 'approve' | 'deny') => {
    if (!pending) return;
    setDialogError(null);
    setPasswordError(null);
    setDeciding(choice);
    try {
      if (choice === 'approve') await approveConnect(pending.code, password, chosen);
      else await denyConnect(pending.code);
      const name = pending.request.name;
      setPending(null);
      setCode('');
      forgetCodeInAddress();
      if (isLinkCode(pending.code, initialCode)) onCodeSpent?.();
      setNotice(t(choice === 'approve' ? 'connect.approved' : 'connect.denied', { name }));
      if (choice === 'approve') onConnected();
    } catch (err) {
      const { problem, message } = refusal(choice, err);
      // A code that is gone cannot be answered any more: back to the field, with why.
      if (isCodeGone(problem)) {
        setPending(null);
        forgetCodeInAddress();
        if (isLinkCode(pending.code, initialCode)) onCodeSpent?.();
        setCodeError(message);
      } else if (problemField(problem) === 'password') {
        setPasswordError(message);
      } else {
        setDialogError(message);
      }
    } finally {
      setDeciding(null);
    }
  };

  const toggle = (scope: TokenScope) =>
    setChosen((current) => (current.includes(scope) ? current.filter((s) => s !== scope) : [...current, scope]));

  const until = (iso: string) =>
    new Date(iso).toLocaleTimeString(language === 'cs' ? 'cs-CZ' : 'en-GB', { hour: '2-digit', minute: '2-digit' });

  const request = pending?.request ?? null;

  return (
    <View style={styles.section}>
      <Text style={[styles.title, { color: palette.text }]}>{t('connect.title')}</Text>
      <Text style={[styles.muted, { color: palette.textMuted }]}>{t('connect.intro')}</Text>
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {error ? <Banner tone="error">{error}</Banner> : null}

      <View style={styles.entry}>
        <View style={styles.field}>
          <TextField
            label={t('connect.code')}
            value={code}
            onChangeText={(text) => {
              setCode(formatCodeInput(text));
              setCodeError(null);
            }}
            errorText={codeError}
            placeholder="XXXX-XXXX"
            autoCapitalize="characters"
            autoCorrect={false}
            autoComplete="off"
            editable={!looking}
            onSubmitEditing={() => void lookUp(code)}
            returnKeyType="go"
            style={styles.codeInput}
          />
        </View>
        <Button
          label={t('connect.find')}
          online
          loading={looking}
          disabled={!code}
          onPress={() => void lookUp(code)}
        />
      </View>

      <Dialog
        visible={request !== null}
        title={t('connect.requestTitle')}
        subtitle={request ? t('connect.requestApp', { app: request.app, name: request.name }) : undefined}
        onClose={close}
        footer={
          <>
            <Button
              label={t('connect.deny')}
              variant="secondary"
              online
              loading={deciding === 'deny'}
              disabled={deciding !== null}
              onPress={() => void decide('deny')}
              style={styles.dialogAction}
            />
            <Button
              label={t('connect.approve')}
              online
              loading={deciding === 'approve'}
              disabled={deciding !== null || !password || chosen.length === 0}
              onPress={() => void decide('approve')}
              style={styles.dialogAction}
            />
          </>
        }
      >
        {dialogError ? <Banner tone="error">{dialogError}</Banner> : null}
        <View style={[styles.codeCheck, { borderColor: palette.warning, backgroundColor: palette.warningSoft }]}>
          <Text
            selectable
            accessibilityLabel={pending ? pending.code.split('').join(' ') : undefined}
            style={[styles.bigCode, { color: palette.text }]}
          >
            {pending?.code}
          </Text>
          <Text style={[styles.checkText, { color: palette.text }]}>{t('connect.checkCode')}</Text>
        </View>
        <Text style={[styles.subheading, { color: palette.textMuted }]}>{t('connect.mayDo')}</Text>
        <View style={styles.scopes}>
          {(request?.scopes ?? []).map((scope) => {
            const ticked = chosen.includes(scope);
            return (
              <Pressable
                key={scope}
                accessibilityRole="checkbox"
                aria-checked={ticked}
                onPress={() => toggle(scope)}
                style={[styles.scope, { borderColor: palette.border }]}
              >
                <Checkbox state={ticked ? 'checked' : 'unchecked'} />
                <Text style={[styles.scopeLabel, { color: palette.text }]}>
                  {scopeLabel(scope, t)}
                </Text>
              </Pressable>
            );
          })}
        </View>
        {request && chosen.length === 0 ? (
          <Text style={[styles.meta, { color: palette.danger }]}>{t('connect.pickOne')}</Text>
        ) : null}
        <Text style={[styles.meta, { color: palette.textMuted }]}>{t('connect.cannot')}</Text>
        {request ? (
          <Text style={[styles.meta, { color: palette.textMuted }]}>
            {t('connect.codeUntil', { time: until(request.expires_at) })}
          </Text>
        ) : null}
        <TextField
          label={t('connect.password')}
          value={password}
          onChangeText={(text) => {
            setPassword(text);
            setPasswordError(null);
          }}
          errorText={passwordError}
          secureTextEntry
          autoCapitalize="none"
          editable={deciding === null}
          onSubmitEditing={() => {
            if (password && chosen.length > 0) void decide('approve');
          }}
        />
      </Dialog>
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.lg },
  title: { fontSize: 20, fontWeight: '700' },
  muted: { fontSize: 15, lineHeight: 22 },
  entry: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', gap: spacing.sm },
  field: { flexGrow: 1, flexBasis: 200 },
  codeInput: { fontFamily: 'monospace', fontSize: 18, letterSpacing: 2 },
  codeCheck: {
    alignItems: 'center',
    gap: spacing.sm,
    borderWidth: 2,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.md,
  },
  bigCode: { fontFamily: 'monospace', fontSize: 32, fontWeight: '700', letterSpacing: 4 },
  checkText: { fontSize: 15, lineHeight: 21, textAlign: 'center' },
  subheading: { fontSize: 12, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
  scopes: { gap: spacing.sm },
  scope: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  scopeLabel: { flex: 1, fontSize: 15 },
  meta: { fontSize: 13, lineHeight: 18 },
  dialogAction: { flexGrow: 1, flexBasis: 120 },
});
