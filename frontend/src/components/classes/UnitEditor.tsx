import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useDeckLessons } from '../../hooks/useDeckLessons';
import { useI18n, type TranslationKey } from '../../i18n';
import { titleOf } from '../../lib/languages';
import {
  draftOf,
  draftProblem,
  lessonsGone,
  moved,
  unitToSave,
  type DraftProblem,
  type ItemDraft,
  type UnitDraft,
} from '../../lib/curriculum';
import type { UnitInput } from '../../api/teaching';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../../theme';
import type { ClassUnit, DeckMeta } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import Card from '../Card';
import LessonPicker from '../LessonPicker';
import SearchSelect from '../SearchSelect';
import TextField from '../TextField';
import OpeningPicker from './OpeningPicker';

/** Homework or a test of the class, to put into a unit. */
export type Work = { kind: 'homework' | 'test'; id: string; title: string; due_at: string | null };

type Props = {
  /** Null for a new unit. */
  unit: ClassUnit | null;
  /** The decks a class can study. */
  decks: DeckMeta[];
  /** Everything set for the class. */
  work: Work[];
  busy: boolean;
  onSave: (unit: UnitInput) => void;
  onCancel: () => void;
};

const PROBLEMS: Record<DraftProblem, TranslationKey> = {
  title: 'curriculum.needTitle',
  when: 'curriculum.needDate',
  note: 'curriculum.needNote',
  link: 'curriculum.badLink',
  lessons: 'classes.lessonsGone',
};

const blank: Omit<ItemDraft, 'id' | 'kind'> = {
  title: '', deck_id: null, lesson_keys: [], available: true,
  assignment_id: null, test_id: null, due_at: null, text: '', url: '',
};
let added = 0;
/** An item not saved yet: its id only tells it apart on this page. */
const newItem = (kind: ItemDraft['kind'], fields: Partial<ItemDraft>): ItemDraft => ({
  ...blank, ...fields, kind, id: `new-${(added += 1)}`,
});

/** Writing or changing one unit: its title, when it opens and what is in it. */
export default function UnitEditor({ unit, decks, work, busy, onSave, onCancel }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [opened] = useState(() => draftOf(unit));
  const [draft, setDraft] = useState<UnitDraft>(opened);
  const [problem, setProblem] = useState<DraftProblem | null>(null);
  useUnsavedChanges(JSON.stringify(draft) !== JSON.stringify(opened) && !busy);

  const { lessons, keys } = useDeckLessons(draft.items.flatMap((item) => item.deck_id ?? []));
  const patch = (fields: Partial<UnitDraft>) => {
    setProblem(null);
    setDraft((current) => ({ ...current, ...fields }));
  };
  const patchItem = (id: string, fields: Partial<ItemDraft>) =>
    patch({ items: draft.items.map((item) => (item.id === id ? { ...item, ...fields } : item)) });
  const add = (item: ItemDraft) => patch({ items: [...draft.items, item] });

  const save = () => {
    const found = draftProblem(draft, keys);
    setProblem(found);
    if (!found) onSave(unitToSave(draft, keys));
  };

  const nameOf = (item: ItemDraft): string => {
    if (item.kind === 'note') return item.title.trim() || t('curriculum.note');
    const deck = decks.find((candidate) => candidate.id === item.deck_id);
    return item.kind === 'lessons' ? titleOf(deck ?? item, meaningLanguage) : item.title;
  };
  const kinds: Record<ItemDraft['kind'], string> = {
    lessons: t('curriculum.lessons'),
    homework: t('curriculum.homework'),
    test: t('curriculum.test'),
    note: t('curriculum.note'),
  };
  const placeable = work.filter(
    (one) => !draft.items.some((item) => item[one.kind === 'homework' ? 'assignment_id' : 'test_id'] === one.id),
  );
  const ownDeck = draft.items.some((item) => decks.some((deck) => deck.id === item.deck_id && deck.kind !== 'library'));
  const closed = draft.opening !== 'now';

  return (
    <Card>
      <View style={styles.form}>
        <Text style={[styles.heading, { color: palette.text }]}>
          {unit ? t('curriculum.editUnit') : t('curriculum.addUnit')}
        </Text>
        <TextField
          label={t('curriculum.unitTitle')}
          value={draft.title}
          onChangeText={(title) => patch({ title })}
          placeholder={t('curriculum.unitTitlePlaceholder')}
          maxLength={128}
          editable={!busy}
        />
        <OpeningPicker
          opening={draft.opening}
          opensAt={draft.opens_at}
          onOpening={(opening) => patch({ opening })}
          onOpensAt={(opens_at) => patch({ opens_at })}
          dateLabel={t('curriculum.opensAt')}
          disabled={busy}
        />

        {draft.items.map((item, index) => {
          const name = nameOf(item);
          const all = lessons[item.deck_id ?? ''] ?? [];
          return (
            <View key={item.id} style={[styles.item, { borderColor: palette.border }]}>
              <View style={styles.itemHead}>
                <View style={styles.itemName}>
                  <Text style={[styles.kind, { color: palette.textMuted }]}>{kinds[item.kind]}</Text>
                  <Text style={[styles.name, { color: palette.text }]}>{name}</Text>
                </View>
                <View style={styles.row}>
                  <Button
                    size="sm"
                    variant="ghost"
                    label="↑"
                    accessibilityLabel={t('classes.moveUp', { title: name })}
                    disabled={index === 0}
                    onPress={() => patch({ items: moved(draft.items, index, -1) })}
                  />
                  <Button
                    size="sm"
                    variant="ghost"
                    label="↓"
                    accessibilityLabel={t('classes.moveDown', { title: name })}
                    disabled={index === draft.items.length - 1}
                    onPress={() => patch({ items: moved(draft.items, index, 1) })}
                  />
                  <Button
                    size="sm"
                    variant="ghost"
                    label={t('classes.removeStudy')}
                    accessibilityLabel={`${t('classes.removeStudy')}: ${name}`}
                    onPress={() => patch({ items: draft.items.filter((other) => other.id !== item.id) })}
                  />
                </View>
              </View>
              {item.kind === 'lessons' ? (
                <>
                  {!item.available ? <Banner>{t('classes.studyUnavailable')}</Banner> : null}
                  {lessonsGone(item.lesson_keys, keys[item.deck_id!] ?? null) ? (
                    <Banner>{t('classes.lessonsGone')}</Banner>
                  ) : null}
                  {all.length > 0 ? (
                    <LessonPicker
                      lessons={all}
                      selected={item.lesson_keys.filter((key) => keys[item.deck_id!].has(key))}
                      onChange={(lesson_keys) => patchItem(item.id, { lesson_keys })}
                    />
                  ) : null}
                </>
              ) : item.kind === 'note' ? (
                <>
                  <TextField
                    label={t('curriculum.noteTitle')}
                    value={item.title}
                    onChangeText={(title) => patchItem(item.id, { title })}
                    maxLength={128}
                    editable={!busy}
                  />
                  <TextField
                    label={t('curriculum.noteText')}
                    value={item.text}
                    onChangeText={(text) => patchItem(item.id, { text })}
                    placeholder={t('curriculum.noteTextPlaceholder')}
                    multiline
                    numberOfLines={3}
                    maxLength={10_000}
                    editable={!busy}
                  />
                  <TextField
                    label={t('curriculum.noteLink')}
                    value={item.url}
                    onChangeText={(url) => patchItem(item.id, { url })}
                    placeholder="https://"
                    autoCapitalize="none"
                    autoCorrect={false}
                    maxLength={2048}
                    editable={!busy}
                  />
                </>
              ) : null}
            </View>
          );
        })}

        <View style={styles.adders}>
          <View style={styles.adder}>
            <SearchSelect
              label={t('curriculum.addLessons')}
              multiple={false}
              options={decks.map((deck) => ({
                value: deck.id,
                label: titleOf(deck, meaningLanguage),
                hint: deck.is_owner ? t('home.yours') : undefined,
              }))}
              selected={[]}
              onChange={([deck_id]) => (deck_id ? add(newItem('lessons', { deck_id })) : undefined)}
              placeholder={t('classes.addStudyPlaceholder')}
              searchPlaceholder={t('stats.deckSearch')}
              noMatches={t('stats.deckNoMatches')}
              disabled={busy}
            />
          </View>
          {placeable.length > 0 ? (
            <View style={styles.adder}>
              <SearchSelect
                label={t('curriculum.addWork')}
                multiple={false}
                options={placeable.map((one) => ({
                  value: `${one.kind}:${one.id}`,
                  label: one.title,
                  hint: kinds[one.kind],
                }))}
                selected={[]}
                onChange={([value]) => {
                  const one = placeable.find((candidate) => `${candidate.kind}:${candidate.id}` === value);
                  if (!one) return;
                  add(
                    newItem(one.kind, {
                      title: one.title,
                      due_at: one.due_at,
                      [one.kind === 'homework' ? 'assignment_id' : 'test_id']: one.id,
                    }),
                  );
                }}
                placeholder={t('curriculum.addWorkPlaceholder')}
                searchPlaceholder={t('curriculum.addWorkSearch')}
                noMatches={t('select.noMatches')}
                disabled={busy}
              />
            </View>
          ) : null}
        </View>
        <View style={styles.row}>
          <Button
            size="sm"
            variant="secondary"
            label={t('curriculum.addNote')}
            disabled={busy}
            onPress={() => add(newItem('note', {}))}
          />
        </View>
        <Text style={[styles.hint, { color: palette.textMuted }]}>{t('curriculum.newWorkHint')}</Text>
        {ownDeck && closed ? <Banner>{t('curriculum.deckNotLocked')}</Banner> : null}

        {problem ? <Banner tone="error">{t(PROBLEMS[problem])}</Banner> : null}
        <View style={styles.row}>
          <Button label={t('common.save')} loading={busy} onPress={save} />
          <Button label={t('common.cancel')} variant="secondary" disabled={busy} onPress={onCancel} />
        </View>
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  form: { gap: spacing.lg },
  heading: { fontSize: 18, fontWeight: '700' },
  item: { borderWidth: 1, borderRadius: radius.md, padding: spacing.md, gap: spacing.md },
  itemHead: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  itemName: { flexShrink: 1 },
  kind: { fontSize: 11, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase' },
  name: { fontSize: 16, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  adders: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
  adder: { flexGrow: 1, flexBasis: 260, maxWidth: 420 },
});
