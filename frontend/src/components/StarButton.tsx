import React from 'react';
import { Pressable, StyleSheet } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { useAuth } from '../context/AuthContext';
import { useFavourites } from '../context/FavouritesContext';
import { useI18n } from '../i18n';
import { useTheme } from '../theme';

const STAR = 'M12 3.2l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 17l-5.4 2.9 1.1-6.1-4.5-4.2 6.1-.8Z';

type Props = {
  /** What gets the star (`exercises/items.ts`). */
  item: string;
  /** The word or kanji, for screen readers. */
  name: string;
};

/** Puts a word or kanji among the favourites, or takes it out. */
export default function StarButton({ item, name }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { isAuthenticated, isGuest } = useAuth();
  const { isStarred, setStarred } = useFavourites();
  if (!isAuthenticated && !isGuest) return null;
  const on = isStarred(item);

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={t(on ? 'favourites.remove' : 'favourites.add', { name })}
      aria-pressed={on}
      onPress={() => setStarred(item, !on)}
      hitSlop={6}
      style={({ hovered }: any) => [styles.button, hovered && { backgroundColor: palette.surfaceAlt }]}
    >
      <Svg width={22} height={22} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
        <Path
          d={STAR}
          fill={on ? palette.warning : 'none'}
          stroke={on ? palette.warning : palette.textMuted}
          strokeWidth={1.8}
          strokeLinejoin="round"
        />
      </Svg>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: { width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center' },
});
