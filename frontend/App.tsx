import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { initialWindowMetrics, SafeAreaProvider } from 'react-native-safe-area-context';

import AppHeader from './src/components/AppHeader';
import AppSidebar from './src/components/AppSidebar';
import OfflineBanner from './src/components/OfflineBanner';
import { AuthProvider } from './src/context/AuthContext';
import { FavouritesProvider } from './src/context/FavouritesContext';
import { FocusProvider } from './src/context/FocusContext';
import { GardenProvider } from './src/context/GardenContext';
import { NetworkProvider, useNetwork } from './src/context/NetworkContext';
import { ScriptProvider } from './src/context/ScriptContext';
import { SyncProvider } from './src/context/SyncContext';
import { useIncomingText } from './src/hooks/useIncomingText';
import { useResponsive } from './src/hooks/useResponsive';
import { useSidebarSwipe } from './src/hooks/useSidebarSwipe';
import { useTakenEdges } from './src/hooks/useTakenEdges';
import { I18nProvider } from './src/i18n';
import { NavigationProvider } from './src/navigation/NavigationContext';
import Navigator from './src/navigation/Navigator';
import { AppThemeProvider, useTheme } from './src/theme';

function AppShell() {
  const { palette, isDark } = useTheme();
  const { isCompact } = useResponsive();
  const taken = useTakenEdges();
  useIncomingText();

  // The sidebar is docked open on a desktop-sized window and closed on a phone,
  // where it covers the page. Tied to the breakpoint rather than set once, so
  // resizing the browser does not leave a drawer stranded over the content.
  const [sidebarOpen, setSidebarOpen] = useState(!isCompact);
  useEffect(() => setSidebarOpen(!isCompact), [isCompact]);
  // On a phone a sideways swipe works the menu too: right opens it, left closes it.
  const swipe = useSidebarSwipe(isCompact, sidebarOpen, setSidebarOpen);

  // The offline notice, closed by the user: the header then shows an icon
  // instead. Only for this spell offline — the next one shows the notice again.
  const { isOnline } = useNetwork();
  const [offlineHidden, setOfflineHidden] = useState(false);
  useEffect(() => {
    if (isOnline) setOfflineHidden(false);
  }, [isOnline]);

  return (
    <View
      style={[
        styles.root,
        {
          backgroundColor: palette.background,
          // The header keeps clear of the top itself, in its own colour.
          paddingBottom: taken.bottom,
          paddingLeft: taken.left,
          paddingRight: taken.right,
        },
      ]}
      {...swipe}
    >
      <StatusBar style={isDark ? 'light' : 'dark'} />
      <AppHeader
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen((open) => !open)}
        offlineHidden={offlineHidden}
        onShowOffline={() => setOfflineHidden(false)}
      />
      <OfflineBanner offlineHidden={offlineHidden} onHideOffline={() => setOfflineHidden(true)} />
      <View style={styles.body}>
        <AppSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
        <View style={styles.content}>
          <Navigator />
        </View>
      </View>
    </View>
  );
}

export default function App() {
  return (
    // Appearance and language wrap everything, so even the login screen and
    // error states are themed and translated. Network sits above auth because
    // auth's start-up revalidation needs to tolerate being offline.
    <SafeAreaProvider initialMetrics={initialWindowMetrics}>
      <AppThemeProvider>
        <I18nProvider>
          <NetworkProvider>
            <AuthProvider>
              {/* Sync needs to know who is signed in and what the connection
                  is; the garden replays the sync queue, so it sits inside. */}
              <SyncProvider>
                <GardenProvider>
                  <FocusProvider>
                    <FavouritesProvider>
                      <ScriptProvider>
                        <NavigationProvider>
                          <AppShell />
                        </NavigationProvider>
                      </ScriptProvider>
                    </FavouritesProvider>
                  </FocusProvider>
                </GardenProvider>
              </SyncProvider>
            </AuthProvider>
          </NetworkProvider>
        </I18nProvider>
      </AppThemeProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
  },
  body: {
    flex: 1,
    flexDirection: 'row',
  },
  content: {
    flex: 1,
    // Without this the page's own ScrollView can be stretched by wide content
    // (a long table of kanji) instead of scrolling inside its column.
    minWidth: 0,
  },
});
