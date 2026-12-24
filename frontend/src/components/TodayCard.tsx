import React from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '../context/AuthContext';
import { useSync } from '../context/SyncContext';
import { useToday } from '../hooks/useToday';
import { useI18n } from '../i18n';
import { SET_SIZES, type SetSize } from '../lib/today';
import { useNavigation } from '../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';
import Card from './Card';
import OptionRow from './OptionRow';

/** How long one card takes, about. */
const MINUTES_PER_CARD = 0.3;

/**
 * Today's set of flash cards. It never says how many cards wait, nor for how
 * long (PRINCIPLES.md, 9): there is a small set, or it is done.
 */
export default function TodayCard({ sets = false }: { /** Offer the other small sets too. */ sets?: boolean }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { navigate } = useNavigation();
  const { isAuthenticated, isGuest } = useAuth();
  const { status } = useSync();
  const { today, size, setSize } = useToday();
  const start = (params: { set: 'today' | 'new' | 'tricky' | 'draw'; size?: number }) =>
    isAuthenticated || isGuest ? navigate('review', params) : navigate('login', { redirectTo: 'decks' });
  const text = [styles.text, { color: palette.textMuted }];
  const others = today && sets
    ? ([
        ['new', today.hasNew, 'today.learnNew', 'today.learnNewHint'],
        ['tricky', today.hasTricky, 'today.tricky', 'today.trickyHint'],
        ['draw', today.hasDraw, 'today.draw', 'today.drawHint'],
      ] as const).filter(([, has]) => has)
    : [];

  return (
    <>
      <Card>
        <View style={styles.body} testID="today">
          <Text accessibilityRole="header" style={[styles.title, { color: palette.text }]}>{t('today.title')}</Text>
          {today === null || (!today.hasDecks && status === 'syncing') ? (
            <ActivityIndicator color={palette.primary} />
          ) : today.done ? (
            <>
              <Text style={[styles.done, { color: palette.text }]}>{t('today.done')}</Text>
              <Text style={text}>{t('today.doneBody')}</Text>
              {today.hasToday ? (
                <View style={styles.row}>
                  <Button variant="secondary" label={t('today.more')} onPress={() => start({ set: 'today', size })} />
                </View>
              ) : null}
            </>
          ) : today.hasToday ? (
            <>
              <Text style={text}>{t('today.body', { minutes: Math.max(1, Math.round(size * MINUTES_PER_CARD)) })}</Text>
              <View style={styles.row}>
                <Button label={t('today.start')} onPress={() => start({ set: 'today', size })} />
                <View accessibilityRole="radiogroup" accessibilityLabel={t('today.size')}>
                  <OptionRow<`${SetSize}`>
                    size="sm"
                    selected={`${size}`}
                    onSelect={(value) => setSize(Number(value) as SetSize)}
                    choices={SET_SIZES.map((one) => ({ value: `${one}`, label: String(one) }))}
                  />
                </View>
              </View>
            </>
          ) : (
            <Text style={text}>{t(today.hasDecks ? 'today.nothing' : 'today.noDecks')}</Text>
          )}
        </View>
      </Card>
      {others.length ? (
        <View style={styles.sets}>
          {others.map(([set, , label, hint]) => (
            <View key={set} style={[styles.set, { borderColor: palette.border, backgroundColor: palette.surface }]}>
              <Text style={text}>{t(hint)}</Text>
              <Button size="sm" variant="secondary" label={t(label)} onPress={() => start({ set })} />
            </View>
          ))}
        </View>
      ) : null}
    </>
  );
}

const styles = StyleSheet.create({
  body: { gap: spacing.md },
  title: { fontSize: 22, fontWeight: '800' },
  done: { fontSize: 17, fontWeight: '600' },
  text: { fontSize: 15, lineHeight: 22 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.lg },
  sets: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  set: {
    flexGrow: 1,
    flexBasis: 240,
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.lg,
    padding: spacing.lg,
    alignItems: 'flex-start',
    justifyContent: 'space-between',
  },
});
