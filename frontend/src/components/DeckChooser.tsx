import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useI18n } from '../i18n';
import { sharedDecks, sortDecks } from '../lib/deckProgress';
import { activeUnits, placeInOrder, unitKey, unitsOf, unitTitle, type Learning } from '../lib/deckUnits';
import { classDecks } from '../lib/focus';
import { titleOf } from '../lib/languages';
import type { ClassDecksChoice, PracticeSetup, UnitRef } from '../lib/preferences';
import { radius, spacing, useTheme } from '../theme';
import type { Classroom, DeckDetail } from '../types';
import Checkbox, { type CheckState } from './Checkbox';
import TextField from './TextField';

type Chosen = PracticeSetup['decks'];

type Props = {
  decks: DeckDetail[];
  room: Classroom | null;
  rooms: Classroom[];
  /** The learner's own decks listed under the class. */
  own: ClassDecksChoice | null;
  learning: Learning;
  chosen: Chosen;
  /** What the choice comes to now, part by part: that is ticked, also while it follows something. */
  now: UnitRef[];
  onChange: (chosen: Chosen) => void;
  /** Whether the class is at anything that can be practised. */
  classIsAt: string | null;
};

/**
 * Which decks to practise: those being learned, wherever that is by then, or
 * any picked by hand. An order is a group of decks, and a deck with lessons
 * is one too; a group is ticked whole or in part.
 */
export default function DeckChooser({ decks, room, rooms, own, learning, chosen, now, onChange, classIsAt }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const orderId = learning.order?.deck_id ?? null;
  const refs = typeof chosen === 'string' ? now : chosen;
  const picked = new Set(refs.map(unitKey));

  const groups = useMemo(() => {
    const order = decks.find((deck) => deck.id === orderId) ?? null;
    const placed = decks.map((deck) => ({ ...deck, progress: null, place: placeInOrder(deck, order) }));
    if (room) return [{ title: t('practice.classDecks', { name: room.name }), decks: classDecks(placed, room, own) }];
    return [
      ...sharedDecks(placed, []).filter((group) => group.kanjibase).map((group) => ({ title: t('nav.kanjibase'), decks: sortDecks(group.decks, 'name') })),
      { title: t('myDecks.yours'), decks: sortDecks(placed.filter((deck) => deck.is_owner), 'order') },
      ...sharedDecks(placed, rooms)
        .filter((group) => !group.kanjibase)
        .map((group) => ({
          title: group.classroom ? t('myDecks.fromClass', { name: group.classroom.name }) : t('myDecks.fromOthers'),
          decks: sortDecks(group.decks, 'name'),
        })),
    ];
  }, [decks, orderId, room, rooms, own, t]);

  const allOf = (deck: DeckDetail) => (deck.lessons ?? []).map((lesson): UnitRef => ({ deck_id: deck.id, lesson: lesson.key }));
  const stateOf = (deck: DeckDetail): CheckState => {
    if (picked.has(deck.id)) return 'checked';
    const count = allOf(deck).filter((ref) => picked.has(unitKey(ref))).length;
    return count === 0 ? 'unchecked' : count === (deck.lessons ?? []).length ? 'checked' : 'partial';
  };
  const toggleDeck = (deck: DeckDetail) => {
    const rest = refs.filter((ref) => ref.deck_id !== deck.id);
    onChange(stateOf(deck) === 'checked' ? rest : [...rest, { deck_id: deck.id, lesson: null }]);
  };
  const togglePart = (deck: DeckDetail, ref: UnitRef) => {
    const rest = refs.filter((one) => one.deck_id !== deck.id);
    const parts = picked.has(deck.id) ? allOf(deck) : refs.filter((one) => one.deck_id === deck.id);
    const key = unitKey(ref);
    const next = parts.some((one) => unitKey(one) === key) ? parts.filter((one) => unitKey(one) !== key) : [...parts, ref];
    onChange([...rest, ...next]);
  };

  const follows = room ? 'class' : 'active';
  const active = room ? [] : activeUnits(decks, learning);
  const followHint = room ? classIsAt : active.map((unit) => unitTitle(unit, meaningLanguage)).join(', ');
  const needle = query.trim().toLocaleLowerCase();

  const row = (key: string, label: string, hint: string | null, state: CheckState, onPress: () => void, inset = false, role: 'checkbox' | 'radio' = 'checkbox') => (
    <Pressable
      key={key}
      accessibilityRole={role}
      accessibilityLabel={label}
      aria-checked={state === 'partial' ? 'mixed' : state === 'checked'}
      onPress={onPress}
      style={[
        styles.row,
        inset && styles.inset,
        { borderColor: state === 'unchecked' ? palette.border : palette.primary, backgroundColor: state === 'checked' ? palette.primarySoft : palette.surface },
      ]}
    >
      <Checkbox state={state} size={20} />
      <View style={styles.text}>
        <Text style={[styles.title, { color: palette.text }]}>{label}</Text>
        {hint ? <Text style={[styles.hint, { color: palette.textMuted }]} numberOfLines={1}>{hint}</Text> : null}
      </View>
    </Pressable>
  );

  return (
    <>
      {followHint
        ? row('follow', t(room ? 'practice.whereClassIs' : 'practice.activeDecks'), followHint, chosen === follows ? 'checked' : 'unchecked', () => onChange(chosen === follows ? [] : follows))
        : null}
      <TextField
        value={query}
        onChangeText={setQuery}
        placeholder={t('practice.searchDecks')}
        accessibilityLabel={t('practice.searchDecks')}
        autoCorrect={false}
      />
      {groups.map((group) => {
        const shown = group.decks.filter(
          (deck) =>
            titleOf(deck, meaningLanguage).toLocaleLowerCase().includes(needle) ||
            unitsOf(deck, deck.id).some((unit) => unitTitle(unit, meaningLanguage).toLocaleLowerCase().includes(needle)),
        );
        if (shown.length === 0) return null;
        return (
          <View key={group.title} style={styles.group}>
            <Text style={[styles.heading, { color: palette.textMuted }]}>{group.title}</Text>
            {shown.map((deck) => {
              const parts = deck.lessons?.length ? unitsOf(deck, deck.id) : [];
              // An order is only a group, so it shows its decks; so does one picked in part, or searched.
              const expanded = open[deck.id] ?? (needle !== '' || room !== null || deck.id === orderId || (deck.kind === 'library' && group.decks.length === 1) || stateOf(deck) === 'partial');
              return (
                <View key={deck.id} style={styles.group}>
                  <View style={styles.deck}>
                    <View style={styles.grow}>
                      {row(
                        deck.id,
                        titleOf(deck, meaningLanguage),
                        parts.length ? t('practice.partsAndKanji', { parts: parts.length, words: deck.entries.reduce((total, entry) => total + entry.vocab.length, 0) }) : null,
                        stateOf(deck),
                        () => toggleDeck(deck),
                      )}
                    </View>
                    {parts.length ? (
                      <Pressable
                        accessibilityRole="button"
                        accessibilityLabel={t(expanded ? 'practice.hideParts' : 'practice.showParts', { name: titleOf(deck, meaningLanguage) })}
                        aria-expanded={expanded}
                        hitSlop={8}
                        onPress={() => setOpen({ ...open, [deck.id]: !expanded })}
                        style={styles.fold}
                      >
                        <Text style={[styles.chevron, { color: palette.textMuted }]}>{expanded ? '▾' : '▸'}</Text>
                      </Pressable>
                    ) : null}
                  </View>
                  {expanded
                    ? parts
                        .filter((unit) => !needle || titleOf(deck, meaningLanguage).toLocaleLowerCase().includes(needle) || unitTitle(unit, meaningLanguage).toLocaleLowerCase().includes(needle))
                        .map((unit) =>
                          row(
                            unit.key,
                            unitTitle(unit, meaningLanguage),
                            unit.lesson?.kanji.join(' ') ?? null,
                            picked.has(deck.id) || picked.has(unit.key) ? 'checked' : 'unchecked',
                            () => togglePart(deck, unit.ref),
                            true,
                          ),
                        )
                    : null}
                </View>
              );
            })}
          </View>
        );
      })}
    </>
  );
}

const styles = StyleSheet.create({
  group: { gap: spacing.sm },
  heading: { fontSize: 12, fontWeight: '700', letterSpacing: 0.6, textTransform: 'uppercase', marginTop: spacing.sm },
  deck: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  grow: { flex: 1 },
  fold: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center' },
  chevron: { fontSize: 18, fontWeight: '700' },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
  },
  inset: { marginLeft: spacing.xl },
  text: { flex: 1 },
  title: { fontSize: 15, fontWeight: '600' },
  hint: { fontSize: 13, lineHeight: 18 },
});
