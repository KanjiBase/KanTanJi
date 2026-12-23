import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { BuildUnitsInput } from '../../api/teaching';
import { useDeckLessons } from '../../hooks/useDeckLessons';
import { useI18n } from '../../i18n';
import { titleOf } from '../../lib/languages';
import { deviceTimeZone, parseWhen, weekdayNames } from '../../lib/when';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../../theme';
import type { DeckMeta, UnitOpening } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import Card from '../Card';
import LessonPicker from '../LessonPicker';
import SearchSelect from '../SearchSelect';
import TextField from '../TextField';
import OpeningPicker from './OpeningPicker';

type Props = {
  /** The decks a class can study. */
  decks: DeckMeta[];
  busy: boolean;
  onBuild: (input: BuildUnitsInput) => void;
  onCancel: () => void;
};

/** A whole curriculum at once: a deck's lessons, a few to a unit, on chosen days. */
export default function BuildFromCourse({ decks, busy, onBuild, onCancel }: Props) {
  const { palette } = useTheme();
  const { t, language, meaningLanguage } = useI18n();
  const [deckId, setDeckId] = useState<string | null>(null);
  const [lessonKeys, setLessonKeys] = useState<string[]>([]);
  const [perUnit, setPerUnit] = useState('1');
  const [opening, setOpening] = useState<UnitOpening>('at');
  const [firstAt, setFirstAt] = useState('');
  const [weekdays, setWeekdays] = useState<number[]>([]);
  useUnsavedChanges(deckId !== null && !busy);

  const { lessons } = useDeckLessons(deckId ? [deckId] : []);
  const all = deckId ? lessons[deckId] : undefined;
  const each = /^\d+$/.test(perUnit.trim()) ? Number(perUnit) : 0;
  const count = each > 0 && all ? Math.ceil((lessonKeys.length || all.length) / each) : 0;
  const first = opening === 'at' ? parseWhen(firstAt) : null;
  const ready = count > 0 && each <= 50 && (opening !== 'at' || first !== null);
  const own = decks.some((deck) => deck.id === deckId && deck.kind !== 'library');

  return (
    <Card>
      <View style={styles.form}>
        <View>
          <Text style={[styles.heading, { color: palette.text }]}>{t('curriculum.build')}</Text>
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('curriculum.buildHint')}</Text>
        </View>
        <View style={styles.narrow}>
          <SearchSelect
            label={t('curriculum.buildDeck')}
            multiple={false}
            options={decks.map((deck) => ({
              value: deck.id,
              label: titleOf(deck, meaningLanguage),
              hint: deck.is_owner ? t('home.yours') : undefined,
            }))}
            selected={deckId ? [deckId] : []}
            onChange={([value]) => {
              setDeckId(value ?? null);
              setLessonKeys([]);
            }}
            placeholder={t('classes.addStudyPlaceholder')}
            searchPlaceholder={t('stats.deckSearch')}
            noMatches={t('stats.deckNoMatches')}
            disabled={busy}
          />
        </View>
        {all?.length === 0 ? <Banner>{t('curriculum.buildNoLessons')}</Banner> : null}
        {all?.length ? <LessonPicker lessons={all} selected={lessonKeys} onChange={setLessonKeys} /> : null}
        <View style={styles.narrow}>
          <TextField
            label={t('curriculum.perUnit')}
            value={perUnit}
            onChangeText={setPerUnit}
            keyboardType="number-pad"
            maxLength={2}
            editable={!busy}
          />
        </View>
        <OpeningPicker
          opening={opening}
          opensAt={firstAt}
          onOpening={setOpening}
          onOpensAt={setFirstAt}
          dateLabel={t('curriculum.firstOpensAt')}
          disabled={busy}
        />
        {opening === 'at' ? (
          <View style={styles.field}>
            <Text style={[styles.label, { color: palette.textMuted }]}>{t('curriculum.weekdays')}</Text>
            <View style={styles.row}>
              {weekdayNames(language).map((name, day) => {
                const active = weekdays.includes(day);
                return (
                  <Pressable
                    key={name}
                    accessibilityRole="checkbox"
                    aria-checked={active}
                    accessibilityLabel={name}
                    onPress={() => setWeekdays(active ? weekdays.filter((one) => one !== day) : [...weekdays, day])}
                    style={[
                      styles.chip,
                      {
                        backgroundColor: active ? palette.primarySoft : palette.surface,
                        borderColor: active ? palette.primary : palette.border,
                      },
                    ]}
                  >
                    <Text style={[styles.chipText, { color: palette.text }]}>{name}</Text>
                  </Pressable>
                );
              })}
            </View>
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('curriculum.weekdaysHint')}</Text>
          </View>
        ) : null}
        {own && opening !== 'now' ? <Banner>{t('curriculum.deckNotLocked')}</Banner> : null}
        <View style={styles.row}>
          <Button
            label={count > 0 ? t('curriculum.buildCount', { count }) : t('curriculum.build')}
            loading={busy}
            disabled={!ready}
            onPress={() =>
              onBuild({
                deck_id: deckId!,
                lesson_keys: lessonKeys.length > 0 ? lessonKeys : null,
                lessons_per_unit: each,
                opening,
                first_at: first,
                weekdays,
                time_zone: deviceTimeZone(),
              })
            }
          />
          <Button label={t('common.cancel')} variant="secondary" disabled={busy} onPress={onCancel} />
        </View>
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  form: { gap: spacing.lg },
  field: { gap: spacing.sm },
  heading: { fontSize: 18, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  narrow: { width: '100%', maxWidth: 420 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: { borderWidth: 1.5, borderRadius: radius.pill, paddingVertical: spacing.xs + 2, paddingHorizontal: spacing.md },
  chipText: { fontSize: 14, fontWeight: '600' },
});
