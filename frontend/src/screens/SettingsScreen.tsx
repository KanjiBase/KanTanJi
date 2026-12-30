import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import AppTokens from '../components/AppTokens';
import ConnectApp, { codeInAddress } from '../components/ConnectApp';
import { asksToSignIn } from '../components/connectCode';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Dialog from '../components/Dialog';
import OptionRow from '../components/OptionRow';
import OrderSettings from '../components/OrderSettings';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { ApiError } from '../api/client';
import { strokesLicence } from '../api/strokes';
import { useAuth } from '../context/AuthContext';
import { useNavigation, useRoute } from '../navigation/NavigationContext';
import { useNetwork } from '../context/NetworkContext';
import { useScript } from '../context/ScriptContext';
import { useSync, type SyncPolicy, type SyncProblem } from '../context/SyncContext';
import { useMeaningLanguages } from '../hooks/useMeaningLanguages';
import { LANGUAGES, useI18n, type Language, type MeaningPreference, type TranslationKey } from '../i18n';
import { languageName, titleOf } from '../lib/languages';
import type { FuriganaChoice } from '../lib/preferences';
import { SCRIPTS, type Script } from '../lib/script';
import { listSavedDecks, type SavedDeck } from '../offline/cache';
import { localStore, requestPersistence, storageEstimate } from '../offline/db';
import { totalBytes } from '../offline/storage';
import {
  THEMES,
  THEME_NAMES,
  radius,
  spacing,
  useAppTheme,
  useTheme,
  type ColorMode,
  type ThemeName,
} from '../theme';

const MODES: { value: ColorMode; labelKey: 'settings.mode.system' | 'settings.mode.light' | 'settings.mode.dark' }[] = [
  { value: 'system', labelKey: 'settings.mode.system' },
  { value: 'light', labelKey: 'settings.mode.light' },
  { value: 'dark', labelKey: 'settings.mode.dark' },
];

/** Bytes as a rough KB/MB/GB figure — the exact number is not interesting here. */
function formatSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function formatWhen(ms: number, language: string): string {
  return new Date(ms).toLocaleString(language === 'cs' ? 'cs-CZ' : 'en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

const POLICY_HINTS: Record<SyncPolicy, TranslationKey> = {
  wifi: 'sync.policyWifiHint',
  any: 'sync.policyAnyHint',
  manual: 'sync.policyManualHint',
};

const PROBLEM_KEYS: Record<Exclude<SyncProblem, null>, TranslationKey> = {
  auth: 'sync.problemAuth',
  network: 'sync.problemNetwork',
  server: 'sync.problemServer',
};

const ENGINE_KEYS = {
  sqlite: 'sync.engineSqlite',
  indexeddb: 'sync.engineIndexedDb',
  memory: 'sync.engineMemory',
} as const satisfies Record<string, TranslationKey>;

type StorageInfo = {
  bytes: number;
  quota: number | null;
  engine: keyof typeof ENGINE_KEYS;
  persisted: boolean | null;
};

/** What each way of writing Japanese is called. */
const SCRIPT_KEYS: Record<Script, TranslationKey> = {
  kanji: 'settings.scriptKanji',
  learnt: 'settings.scriptLearnt',
  kana: 'settings.scriptKana',
};

export default function SettingsScreen() {
  const { palette } = useTheme();
  const { t, language, setLanguage, meaningLanguage, meaningPreference, setMeaningPreference } = useI18n();
  const { script, setScript, furigana, setFurigana } = useScript();
  const meaningLanguages = useMeaningLanguages();
  const { mode, setMode, themeName, setThemeName } = useAppTheme();
  const { user, isAuthenticated, isRestoring, setDisplayName, changePassword, deleteAccount } = useAuth();
  const { reset, navigate } = useNavigation();
  const route = useRoute<'settings'>();
  //-- A code an outside app's link brought along, to connect it.
  const offeredCode = useMemo(() => route.params?.connect ?? codeInAddress(), [route.params?.connect]);
  //-- Once answered or gone it is spent: signing out must not ask to sign in for it again.
  const [spentCode, setSpentCode] = useState<string | null>(null);
  const linkCode = offeredCode === spentCode ? null : offeredCode;
  //-- Bumped when an app is connected: the token list mounts afresh and shows it.
  const [tokensVersion, setTokensVersion] = useState(0);
  const { isOnline, isForcedOffline, setForcedOffline } = useNetwork();
  const sync = useSync();

  const [saved, setSaved] = useState<SavedDeck[]>([]);
  //-- Storage and the downloaded decks: detail few need, so folded away.
  const [storageOpen, setStorageOpen] = useState(false);
  const [storage, setStorage] = useState<StorageInfo>({
    bytes: 0,
    quota: null,
    engine: 'sqlite',
    persisted: null,
  });

  //-- Which account dialog is open, and the fields it is editing.
  const [editing, setEditing] = useState<'name' | 'password' | 'delete' | null>(null);
  const [licence, setLicence] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const openDialog = (which: 'name' | 'password' | 'delete') => {
    setError(null);
    setNotice(null);
    setName(user?.display_name ?? '');
    setCurrentPassword('');
    setNewPassword('');
    setConfirmPassword('');
    setEditing(which);
  };

  const saveName = async () => {
    setError(null);
    setBusy(true);
    try {
      await setDisplayName(name.trim());
      setEditing(null);
      setNotice(t('settings.nameChanged', { name: name.trim() }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const confirmDelete = async () => {
    setError(null);
    setBusy(true);
    try {
      await deleteAccount(currentPassword);
      setEditing(null);
      // `reset`, as on sign-out: every screen behind this one needed the account.
      reset('home');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const savePassword = async () => {
    setError(null);
    // Checked here as well as on the server: the confirmation field only exists
    // on this side, so the server has no way to know they disagreed.
    if (newPassword !== confirmPassword) {
      setError(t('settings.passwordMismatch'));
      return;
    }
    setBusy(true);
    try {
      await changePassword(currentPassword, newPassword);
      setEditing(null);
      setNotice(t('settings.passwordChanged'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };

  const refresh = useCallback(async () => {
    setSaved(await listSavedDecks());
    const [bytes, estimate, store, persisted] = await Promise.all([
      totalBytes(),
      storageEstimate(),
      localStore(),
      requestPersistence(),
    ]);
    setStorage({ bytes, quota: estimate?.quota ?? null, engine: store.engine, persisted });
  }, []);
  // Re-read after every sync: that is when the downloaded decks change.
  useEffect(() => {
    void refresh();
  }, [refresh, sync.version]);

  return (
    <Screen>
      <View style={styles.titleBlock}>
        <Text style={[styles.pageTitle, { color: palette.text }]}>{t('settings.title')}</Text>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('settings.subtitle')}</Text>
      </View>

      {asksToSignIn(linkCode, { isAuthenticated, isRestoring }) ? (
        <Card>
          <View style={styles.section}>
            <Banner>{t('connect.signInFirst')}</Banner>
            <Button label={t('nav.signIn')} onPress={() => navigate('login', { redirectTo: 'settings' })} />
          </View>
        </Card>
      ) : null}

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('settings.language')}
          </Text>
          <OptionRow<Language>
            selected={language}
            onSelect={setLanguage}
            choices={LANGUAGES.map((item) => ({ value: item.code, label: t(item.labelKey) }))}
          />

          {/* Separate from the interface language: the app in English with
              Czech meanings (or the reverse) is a real way to learn. */}
          <Text style={[styles.subheading, { color: palette.textMuted }]}>
            {t('settings.meaningLanguage')}
          </Text>
          <OptionRow<MeaningPreference>
            selected={meaningPreference}
            onSelect={setMeaningPreference}
            choices={[
              { value: 'auto', label: t('settings.meaningAuto') },
              // The chosen one stays on offer even when no course has it (any more).
              ...[...new Set([...meaningLanguages, ...(meaningPreference === 'auto' ? [] : [meaningPreference])])].map(
                (code) => ({ value: code, label: languageName(code, t) }),
              ),
            ]}
          />
          <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
            {t('settings.meaningHint')}
          </Text>

          <Text style={[styles.subheading, { color: palette.textMuted }]}>{t('settings.script')}</Text>
          <OptionRow<Script>
            selected={script}
            onSelect={setScript}
            choices={SCRIPTS.map((value) => ({ value, label: t(SCRIPT_KEYS[value]) }))}
          />
          <Text style={[styles.savedMeta, { color: palette.textMuted }]}>{t('settings.scriptHint')}</Text>

          <Text style={[styles.subheading, { color: palette.textMuted }]}>{t('settings.furigana')}</Text>
          <OptionRow<FuriganaChoice>
            selected={furigana}
            onSelect={setFurigana}
            choices={[
              { value: 'tap', label: t('settings.furiganaTap') },
              { value: 'always', label: t('settings.furiganaAlways') },
            ]}
          />
          <Text style={[styles.savedMeta, { color: palette.textMuted }]}>{t('settings.furiganaHint')}</Text>
        </View>
      </Card>

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('order.title')}</Text>
          <OrderSettings />
        </View>
      </Card>

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('settings.appearance')}
          </Text>
          <OptionRow<ColorMode>
            selected={mode}
            onSelect={setMode}
            choices={MODES.map((item) => ({ value: item.value, label: t(item.labelKey) }))}
          />

          <Text style={[styles.subheading, { color: palette.textMuted }]}>
            {t('settings.colourTheme')}
          </Text>
          <OptionRow<ThemeName>
            selected={themeName}
            onSelect={setThemeName}
            choices={THEME_NAMES.map((name) => ({
              value: name,
              label: t(THEMES[name].labelKey as never),
              swatch: THEMES[name].swatch,
            }))}
          />
        </View>
      </Card>

      {/* Offline and sync. The app works from what is on the device; this is
          where you see what is there, what is waiting to be handed in, and
          when the device is allowed to sync by itself. */}
      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('sync.title')}
          </Text>

          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {sync.pendingCount > 0
              ? t('sync.pendingCount', { count: sync.pendingCount })
              : t('sync.nothingPending')}
            {' '}
            {sync.lastSyncedAt
              ? t('sync.lastSynced', { when: formatWhen(sync.lastSyncedAt, language) })
              : t('sync.neverSynced')}
          </Text>
          {sync.problem ? (
            <Banner tone="error">{t(PROBLEM_KEYS[sync.problem])}</Banner>
          ) : null}
          {sync.notices.length > 0 ? (
            <View style={styles.notices}>
              <Banner tone="error">
                {t('sync.rejectedIntro', { count: sync.notices.length })}
              </Banner>
              {sync.notices.map((notice) => (
                <Text key={notice.opId} style={[styles.savedMeta, { color: palette.textMuted }]}>
                  • {notice.reason}
                </Text>
              ))}
              <Button label={t('common.dismiss')} variant="ghost" onPress={sync.dismissNotices} />
            </View>
          ) : null}

          <View style={styles.accountActions}>
            <Button
              label={sync.status === 'syncing' ? t('sync.syncing') : t('sync.syncNow')}
              loading={sync.status === 'syncing'}
              online
              disabled={sync.status === 'syncing'}
              onPress={() => void sync.syncNow()}
            />
          </View>

          <Text style={[styles.subheading, { color: palette.textMuted }]}>
            {t('sync.policyTitle')}
          </Text>
          <OptionRow<SyncPolicy>
            selected={sync.policy}
            onSelect={sync.setPolicy}
            choices={[
              { value: 'wifi', label: t('sync.policyWifi') },
              { value: 'any', label: t('sync.policyAny') },
              { value: 'manual', label: t('sync.policyManual') },
            ]}
          />
          <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
            {t(POLICY_HINTS[sync.policy])}
          </Text>

          {/* What the device holds: one section, folded by default. The
              summary line says enough to know whether to open it. */}
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ expanded: storageOpen }}
            aria-expanded={storageOpen}
            onPress={() => setStorageOpen((open) => !open)}
            style={({ hovered }: any) => [
              styles.foldHead,
              { borderColor: palette.border, backgroundColor: hovered ? palette.surfaceAlt : 'transparent' },
            ]}
          >
            <View style={styles.foldText}>
              <Text style={[styles.foldTitle, { color: palette.text }]}>{t('sync.storageTitle')}</Text>
              <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
                {t('sync.storageSummary', { size: formatSize(storage.bytes), count: saved.length })}
              </Text>
            </View>
            <Text style={[styles.chevron, { color: palette.textMuted }]}>{storageOpen ? '▾' : '▸'}</Text>
          </Pressable>

          {storageOpen ? (
            <View style={styles.foldBody}>
              <Text style={[styles.muted, { color: palette.textMuted }]}>
                {t('sync.storageUsed', {
                  size: formatSize(storage.bytes),
                  engine: t(ENGINE_KEYS[storage.engine]),
                })}
                {storage.quota
                  ? ` ${t('sync.storageQuota', { quota: formatSize(storage.quota) })}`
                  : ''}
              </Text>
              {storage.persisted === false ? (
                <Text style={[styles.savedMeta, { color: palette.warning }]}>
                  {t('sync.notPersisted')}
                </Text>
              ) : null}

              <Text style={[styles.subheading, { color: palette.textMuted }]}>
                {t('offline.downloadedDecks')}
              </Text>
              {saved.length === 0 ? (
                <Banner>{t('offline.noDownloadedDecks')}</Banner>
              ) : (
                saved.map((deck) => (
                  <View key={deck.id} style={styles.savedRow}>
                    <View style={styles.savedText}>
                      <Text style={[styles.savedTitle, { color: palette.text }]}>{titleOf(deck, meaningLanguage)}</Text>
                      <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
                        {t('offline.savedOn', {
                          date: new Date(deck.savedAt).toLocaleDateString(
                            language === 'cs' ? 'cs-CZ' : 'en-GB',
                          ),
                          size: formatSize(deck.bytes),
                        })}
                      </Text>
                    </View>
                  </View>
                ))
              )}
            </View>
          ) : null}

          <Text style={[styles.subheading, { color: palette.textMuted }]}>
            {t('offline.pinTitle')}
          </Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t('offline.pinDescription')}
          </Text>
          <OptionRow<'on' | 'off'>
            selected={isForcedOffline ? 'on' : 'off'}
            onSelect={(value) => setForcedOffline(value === 'on')}
            choices={[
              { value: 'off', label: t('offline.pinOff') },
              { value: 'on', label: t('offline.pinOn') },
            ]}
          />
        </View>
      </Card>

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>
            {t('settings.account')}
          </Text>
          {user ? (
            <>
              <Text style={[styles.muted, { color: palette.textMuted }]}>
                {t('settings.signedInAs', { name: user.display_name })}
              </Text>
              <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
                {t('settings.usernameFixed', { username: user.username })}
              </Text>
              <View style={[styles.roleChip, { backgroundColor: palette.primarySoft }]}>
                <Text style={[styles.roleText, { color: palette.primary }]}>
                  {t(`settings.role.${user.role}` as never)}
                </Text>
              </View>

              {notice ? <Banner tone="success">{notice}</Banner> : null}
              {error && editing === null ? <Banner tone="error">{error}</Banner> : null}

              <View style={styles.accountActions}>
                <Button
                  label={t('settings.changeName')}
                  variant="secondary"
                  onPress={() => openDialog('name')}
                />
                <Button
                  label={t('settings.changePassword')}
                  variant="secondary"
                  onPress={() => openDialog('password')}
                />
              </View>

              {/* Set apart and worded plainly: this is the one action in
                  Settings that cannot be undone. */}
              <View style={[styles.dangerZone, { borderTopColor: palette.border }]}>
                <Text style={[styles.subheading, { color: palette.danger }]}>
                  {t('settings.deleteAccount')}
                </Text>
                <Text style={[styles.savedMeta, { color: palette.textMuted }]}>
                  {t('settings.deleteAccountHint')}
                </Text>
                <Button
                  label={t('settings.deleteAccount')}
                  variant="danger"
                  onPress={() => openDialog('delete')}
                />
              </View>
            </>
          ) : (
            <Banner>{t('settings.notSignedIn')}</Banner>
          )}
        </View>
      </Card>

      {user ? (
        <Card>
          <View style={styles.apps}>
            <ConnectApp
              initialCode={linkCode}
              onConnected={() => setTokensVersion((v) => v + 1)}
              onCodeSpent={() => setSpentCode(offeredCode)}
            />
            <View style={[styles.appsDivider, { backgroundColor: palette.border }]} />
            <AppTokens key={tokensVersion} />
          </View>
        </Card>
      ) : null}

      <Dialog
        visible={editing === 'name'}
        title={t('settings.changeName')}
        subtitle={t('settings.changeNameHint')}
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setEditing(null)}
              style={styles.dialogAction}
            />
            <Button
              label={t('common.save')}
              onPress={saveName}
              loading={busy}
              disabled={!name.trim() || name.trim() === user?.display_name}
              style={styles.dialogAction}
            />
          </>
        }
      >
        {error ? <Banner tone="error">{error}</Banner> : null}
        <TextField
          label={t('login.displayName', { optional: t('common.optional') })}
          value={name}
          onChangeText={setName}
          placeholder={t('login.displayNamePlaceholder')}
          editable={!busy}
          onSubmitEditing={saveName}
        />
      </Dialog>

      <Card>
        <View style={styles.section}>
          <Text style={[styles.sectionTitle, { color: palette.text }]}>{t('settings.licences')}</Text>
          <Text style={[styles.muted, { color: palette.textMuted }]}>{t('settings.licencesBody')}</Text>
          <View style={styles.accountActions}>
            <Button
              label={t('settings.licencesOpen')}
              variant="secondary"
              onPress={() => void strokesLicence().catch(() => t('settings.licenceFailed')).then(setLicence)}
            />
          </View>
        </View>
      </Card>
      <Dialog
        wide
        visible={licence !== null}
        title={t('settings.licences')}
        onClose={() => setLicence(null)}
        footer={<Button label={t('common.close')} variant="secondary" onPress={() => setLicence(null)} />}
      >
        <Text selectable style={[styles.muted, { color: palette.text }]}>{licence}</Text>
      </Dialog>

      <Dialog
        visible={editing === 'delete'}
        title={t('settings.deleteTitle')}
        subtitle={user?.role === 'student' ? t('settings.deleteBody') : t('settings.deleteBodyTeacher')}
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setEditing(null)}
              style={styles.dialogAction}
            />
            <Button
              label={t('settings.deleteConfirm')}
              onPress={confirmDelete}
              loading={busy}
              online
              disabled={!currentPassword}
              style={{ ...styles.dialogAction, backgroundColor: palette.danger, borderColor: palette.danger }}
            />
          </>
        }
      >
        {error ? <Banner tone="error">{error}</Banner> : null}
        <TextField
          label={t('settings.deletePassword')}
          value={currentPassword}
          onChangeText={setCurrentPassword}
          secureTextEntry
          autoCapitalize="none"
          editable={!busy}
        />
      </Dialog>

      <Dialog
        visible={editing === 'password'}
        title={t('settings.changePassword')}
        subtitle={t('settings.changePasswordHint')}
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button
              label={t('common.cancel')}
              variant="secondary"
              onPress={() => setEditing(null)}
              style={styles.dialogAction}
            />
            <Button
              label={t('common.save')}
              onPress={savePassword}
              loading={busy}
              disabled={!currentPassword || !newPassword || !confirmPassword}
              style={styles.dialogAction}
            />
          </>
        }
      >
        {error ? <Banner tone="error">{error}</Banner> : null}
        <TextField
          label={t('settings.currentPassword')}
          value={currentPassword}
          onChangeText={setCurrentPassword}
          secureTextEntry
          autoCapitalize="none"
          editable={!busy}
        />
        <TextField
          label={t('settings.newPassword')}
          value={newPassword}
          onChangeText={setNewPassword}
          secureTextEntry
          autoCapitalize="none"
          editable={!busy}
        />
        <TextField
          label={t('settings.confirmPassword')}
          value={confirmPassword}
          onChangeText={setConfirmPassword}
          secureTextEntry
          autoCapitalize="none"
          editable={!busy}
          onSubmitEditing={savePassword}
        />
      </Dialog>
    </Screen>
  );
}

const styles = StyleSheet.create({
  dangerZone: { borderTopWidth: 1, paddingTop: 12, marginTop: 8, gap: 6 },
  notices: { gap: spacing.xs },
  titleBlock: { gap: spacing.xs },
  pageTitle: { fontSize: 28, fontWeight: '800', letterSpacing: -0.5 },
  section: { gap: spacing.lg },
  apps: { gap: spacing.xl },
  appsDivider: { height: StyleSheet.hairlineWidth },
  sectionTitle: { fontSize: 20, fontWeight: '700' },
  foldHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  foldText: { flex: 1, gap: 2 },
  foldTitle: { fontSize: 15, fontWeight: '700' },
  chevron: { fontSize: 16, fontWeight: '700' },
  foldBody: { gap: spacing.md },
  subheading: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  muted: { fontSize: 15, lineHeight: 22 },
  roleChip: {
    alignSelf: 'flex-start',
    borderRadius: 999,
    paddingVertical: spacing.xs,
    paddingHorizontal: spacing.md,
  },
  roleText: { fontSize: 13, fontWeight: '700' },
  savedRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  savedText: { flexShrink: 1, gap: 2 },
  savedTitle: { fontSize: 16, fontWeight: '600' },
  savedMeta: { fontSize: 13 },
  accountActions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  dialogAction: { flexGrow: 1, flexBasis: 120 },
});
