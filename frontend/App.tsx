import { StatusBar } from 'expo-status-bar';
import { StyleSheet, View } from 'react-native';

import AppHeader from './src/components/AppHeader';
import { AuthProvider } from './src/context/AuthContext';
import { GardenProvider } from './src/context/GardenContext';
import { I18nProvider } from './src/i18n';
import { NavigationProvider } from './src/navigation/NavigationContext';
import Navigator from './src/navigation/Navigator';
import { AppThemeProvider, useTheme } from './src/theme';

function AppShell() {
  const { palette, isDark } = useTheme();

  return (
    <View style={[styles.root, { backgroundColor: palette.background }]}>
      <StatusBar style={isDark ? 'light' : 'dark'} />
      <AppHeader />
      <View style={styles.content}>
        <Navigator />
      </View>
    </View>
  );
}

export default function App() {
  return (
    // Appearance and language wrap everything, so even the login screen and
    // error states are themed and translated.
    <AppThemeProvider>
      <I18nProvider>
        <AuthProvider>
          <GardenProvider>
            <NavigationProvider>
              <AppShell />
            </NavigationProvider>
          </GardenProvider>
        </AuthProvider>
      </I18nProvider>
    </AppThemeProvider>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
  },
  content: {
    flex: 1,
  },
});
