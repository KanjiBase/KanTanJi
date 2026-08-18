import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../api/client';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import Screen from '../components/Screen';
import TextField from '../components/TextField';
import { useAuth } from '../context/AuthContext';
import { useNavigation, useRoute } from '../navigation/NavigationContext';
import type { RouteName } from '../navigation/routes';
import { spacing, useTheme } from '../theme';

type Mode = 'login' | 'register';

export default function LoginScreen() {
  const { palette } = useTheme();
  const { navigate, replace } = useNavigation();
  const route = useRoute<'login'>();
  const { login, register, continueAsGuest } = useAuth();

  const [mode, setMode] = useState<Mode>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const redirectTo: RouteName = route.params?.redirectTo ?? 'home';

  const submit = async () => {
    setError(null);

    if (!username.trim() || !password) {
      setError('Please fill in both your username and password.');
      return;
    }

    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(username, password);
      } else {
        await register(username, password, displayName.trim() || undefined);
      }
      replace(redirectTo);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Something went wrong. Please try again.',
      );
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
              {mode === 'login' ? 'Sign in' : 'Create an account'}
            </Text>
            <Text style={[styles.subtitle, { color: palette.textMuted }]}>
              {mode === 'login'
                ? 'Sign in to keep practising where you left off.'
                : 'Pick a username and a password of at least 8 characters.'}
            </Text>
          </View>

          {error ? <Banner tone="error">{error}</Banner> : null}

          <View style={styles.form}>
            <TextField
              label="Username"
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
              <TextField
                label="Display name (optional)"
                value={displayName}
                onChangeText={setDisplayName}
                autoCapitalize="words"
                placeholder="How should we greet you?"
                editable={!submitting}
              />
            ) : null}

            <TextField
              label="Password"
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
              label={mode === 'login' ? 'Sign in' : 'Create account'}
              onPress={submit}
              loading={submitting}
              fullWidth
            />
            <Button
              label="Continue as guest"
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
              {mode === 'login'
                ? 'No account yet? Create one'
                : 'Already have an account? Sign in'}
            </Text>
          </Pressable>

          {mode === 'login' ? (
            <Banner>Demo account — username: demo · password: demo1234</Banner>
          ) : null}
        </View>
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: {
    gap: spacing.xl,
  },
  header: {
    gap: spacing.sm,
  },
  title: {
    fontSize: 26,
    fontWeight: '800',
    letterSpacing: -0.5,
  },
  subtitle: {
    fontSize: 15,
    lineHeight: 22,
  },
  form: {
    gap: spacing.lg,
  },
  actions: {
    gap: spacing.md,
  },
  switch: {
    fontSize: 14,
    fontWeight: '600',
    textAlign: 'center',
  },
});
