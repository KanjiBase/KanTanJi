import { useEffect, useRef } from 'react';
import { AppState, Linking, Platform } from 'react-native';

import { offerText, textOfLink } from '../lib/incomingText';
import { takeSharedText } from '../lib/sharedText';
import { useNavigation } from '../navigation/NavigationContext';

/** Opens the page for adding a word when another app sends a text, whether or not this one was running. */
export function useIncomingText(): void {
  const { navigate, route } = useNavigation();
  const latest = useRef({ navigate, route });
  latest.current = { navigate, route };

  useEffect(() => {
    // In a browser a link opens the page itself.
    if (Platform.OS === 'web') return;
    const open = (text: string | null) => {
      if (!text) return;
      offerText(text);
      if (latest.current.route.name !== 'addWord') latest.current.navigate('addWord');
    };
    void Linking.getInitialURL().then((link) => open(textOfLink(link)));
    open(takeSharedText());
    const links = Linking.addEventListener('url', ({ url }) => open(textOfLink(url)));
    const returns = AppState.addEventListener('change', (state) => {
      if (state === 'active') open(takeSharedText());
    });
    return () => {
      links.remove();
      returns.remove();
    };
  }, []);
}
