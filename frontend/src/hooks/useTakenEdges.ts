import { useEffect, useState } from 'react';
import { Keyboard, Platform } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { withKeyboard, type Edges } from '../lib/layout';

/**
 * What the phone takes on each side right now, the keyboard included. The app
 * draws edge to edge, so Android resizes neither the page nor a `Modal` for
 * its bars or the keyboard: each window's root keeps clear of them itself.
 */
export function useTakenEdges(): Edges {
  const insets = useSafeAreaInsets();
  const [keyboard, setKeyboard] = useState(0);

  useEffect(() => {
    const ios = Platform.OS === 'ios';
    const shown = Keyboard.addListener(ios ? 'keyboardWillShow' : 'keyboardDidShow', (event) =>
      setKeyboard(event.endCoordinates.height),
    );
    const hidden = Keyboard.addListener(ios ? 'keyboardWillHide' : 'keyboardDidHide', () => setKeyboard(0));
    return () => {
      shown.remove();
      hidden.remove();
    };
  }, []);

  return withKeyboard(insets, keyboard, Platform.OS === 'android');
}
