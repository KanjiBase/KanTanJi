import { StatusBar } from 'expo-status-bar';
import { StyleSheet, View } from 'react-native';

import AppHeader from './src/components/AppHeader';
import { AuthProvider } from './src/context/AuthContext';
import { GardenProvider } from './src/context/GardenContext';
import { NavigationProvider } from './src/navigation/NavigationContext';
import Navigator from './src/navigation/Navigator';
import { useTheme } from './src/theme';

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
    <AuthProvider>
      <GardenProvider>
        <NavigationProvider>
          <AppShell />
        </NavigationProvider>
      </GardenProvider>
    </AuthProvider>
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
