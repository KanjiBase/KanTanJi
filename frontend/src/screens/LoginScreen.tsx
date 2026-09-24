import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import OptionRow from '../components/OptionRow';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../i18n';
import { useNavigation, useRoute } from '../navigation/NavigationContext';
import type { RouteName } from '../navigation/routes';
import { spacing, useTheme } from '../theme';
import type { UserRole } from '../types';

type Mode = 'login' | 'register';

/** Admin is granted with the CLI, never by signing up. */
type SignUpRole = Extract<UserRole, 'student' | 'teacher'>;

export default function LoginScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate, replace } = useNavigation();
  const route = useRoute<'login'>();
  const { login, register, continueAsGuest } = useAuth();

  const [mode, setMode] = useState<Mode>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [role, setRole] = useState<SignUpRole>('student');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const redirectTo: RouteName = route.params?.redirectTo ?? 'home';

  const submit = async () => {
    setError(null);

    if (!username.trim() || !password) {
      setError(t('login.fillBoth'));
      return;
    }

    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(username, password);
      } else {
        await register(username, password, displayName.trim() || undefined, role);
      }
      replace(redirectTo);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setSubmitting(false);
    }
  };

  const switchMode = () => {
    setMode((current) => (current === 'login' ? 'register' : 'login'));
    setError(null);
  };

  return (
    <Screen centerContent>
      <Card>
        <View style={styles.body}>
          <View style={styles.header}>
            <Text style={[styles.title, { color: palette.text }]}>
              {mode === 'login' ? t('login.signIn') : t('login.createAccount')}
            </Text>
            <Text style={[styles.subtitle, { color: palette.textMuted }]}>
              {mode === 'login' ? t('login.signInSubtitle') : t('login.registerSubtitle')}
            </Text>
          </View>

          {error ? <Banner tone="error">{error}</Banner> : null}

          <View style={styles.form}>
            <TextField
              label={t('login.username')}
              value={username}
              onChangeText={setUsername}
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="username"
              textContentType="username"
              placeholder="demo"
              editable={!submitting}
            />

            {mode === 'register' ? (
              <>
                <TextField
                  label={t('login.displayName', { optional: t('common.optional') })}
                  value={displayName}
                  onChangeText={setDisplayName}
                  autoCapitalize="words"
                  placeholder={t('login.displayNamePlaceholder')}
                  editable={!submitting}
                />
                <View style={styles.field}>
                  <Text style={[styles.fieldLabel, { color: palette.textMuted }]}>
                    {t('login.iAmA')}
                  </Text>
                  <OptionRow<SignUpRole>
                    selected={role}
                    onSelect={setRole}
                    choices={[
                      { value: 'student', label: t('login.roleStudent') },
                      { value: 'teacher', label: t('login.roleTeacher') },
                    ]}
                  />
                </View>
              </>
            ) : null}

            <TextField
              label={t('login.password')}
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              autoCapitalize="none"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              textContentType="password"
              placeholder="••••••••"
              editable={!submitting}
              onSubmitEditing={submit}
              returnKeyType="go"
            />
          </View>

          <View style={styles.actions}>
            <Button
              label={mode === 'login' ? t('login.signIn') : t('login.createAccount')}
              onPress={submit}
              loading={submitting}
              fullWidth
            />
            <Button
              label={t('login.continueAsGuest')}
              variant="secondary"
              onPress={() => {
                continueAsGuest();
                navigate(redirectTo === 'login' ? 'home' : redirectTo);
              }}
              fullWidth
            />
          </View>

          <Pressable onPress={switchMode} accessibilityRole="button">
            <Text style={[styles.switch, { color: palette.primary }]}>
              {mode === 'login' ? t('login.noAccount') : t('login.haveAccount')}
            </Text>
          </Pressable>

          {mode === 'login' ? <Banner>{t('login.demoHint')}</Banner> : null}
        </View>
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: { gap: spacing.xl },
  header: { gap: spacing.sm },
  title: { fontSize: 26, fontWeight: '800', letterSpacing: -0.5 },
  subtitle: { fontSize: 15, lineHeight: 22 },
  form: { gap: spacing.lg },
  field: { gap: spacing.sm },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    letterSpacing: 0.3,
    textTransform: 'uppercase',
  },
  actions: { gap: spacing.md },
  switch: { fontSize: 14, fontWeight: '600', textAlign: 'center' },
});
