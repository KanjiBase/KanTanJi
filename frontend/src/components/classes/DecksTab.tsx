import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { fetchDeck, listDecks } from '../../api/decks';
import * as teaching from '../../api/teaching';
import { useNetwork } from '../../context/NetworkContext';
import { useI18n } from '../../i18n';
import { lessonNameOf, titleOf } from '../../lib/languages';
import { draftOf, lessonsGone, moved, studiesToSave, type StudyDraft } from '../../lib/studies';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../../theme';
import type { Classroom, DeckMeta, Lesson } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import Card from '../Card';
import ConfirmDialog from '../ConfirmDialog';
import LessonPicker from '../LessonPicker';
import SearchSelect from '../SearchSelect';

type Props = {
  room: Classroom;
  /** Whether it is yours to change. */
  teacher: boolean;
  /** Something about the class changed on the server. */
  onChanged: () => Promise<void>;
};

/**
 * What the class studies: its decks in order, each with the lessons it covers.
 * Practise starts its students there, and their progress for the class counts
 * just that. Under it, a teacher's own decks shared with the class besides.
 */
export default function DecksTab({ room, teacher, onChanged }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isOnline } = useNetwork();
  const editable = teacher && isOnline;

  const [decks, setDecks] = useState<DeckMeta[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [unsharing, setUnsharing] = useState<{ id: string; title: string } | null>(null);
  //-- The teacher's changes not saved yet; null is none.
  const [draft, setDraft] = useState<StudyDraft[] | null>(null);
  useUnsavedChanges(draft !== null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const list = await listDecks(signal);
        if (!signal?.aborted) setDecks(list);
      } catch (err) {
        if (signal?.aborted || (err as Error)?.name === 'AbortError') return;
        setDecks([]);
        setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      }
    },
    [t],
  );
  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const studies = draft ?? draftOf(room.studies);

  // The lessons of each deck studied, which come with the deck itself. One that
  // cannot be read keeps the lessons it has.
  const [lessons, setLessons] = useState<Record<string, Lesson[]>>({});
  const studied = studies.map((study) => study.deck_id).sort().join('\t');
  useEffect(() => {
    if (!studied) return;
    let cancelled = false;
    for (const id of studied.split('\t')) {
      fetchDeck(id)
        .then((deck) => {
          if (!cancelled) setLessons((current) => ({ ...current, [id]: deck.lessons ?? [] }));
        })
        .catch(() => undefined);
    }
    return () => {
      cancelled = true;
    };
  }, [studied]);
  const known = useMemo(
    () => Object.fromEntries(Object.entries(lessons).map(([id, list]) => [id, new Set(list.map(({ key }) => key))])),
    [lessons],
  );

  const nameOf = (id: string): string => {
    const named = decks?.find((deck) => deck.id === id) ?? room.studies.find((study) => study.deck_id === id);
    return named ? titleOf(named, meaningLanguage) : t('classes.unknownDeck');
  };
  const change = (next: StudyDraft[]) => {
    setNotice(null);
    setDraft(next);
  };
  const run = async (action: () => Promise<unknown>, done?: string) => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await action();
      await Promise.all([onChanged(), load()]);
      if (done) setNotice(done);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };
  const save = () =>
    run(async () => {
      await teaching.setStudies(room.id, studiesToSave(studies, known));
      await onChanged();
      setDraft(null);
    }, t('classes.studiesSaved'));

  // What a class may study: courses and the teacher's own decks (the server checks).
  const addable = (decks ?? []).filter(
    (deck) => (deck.kind === 'library' || deck.is_owner) && !studies.some((study) => study.deck_id === deck.id),
  );
  // Studying an own deck shares it, so it needs no second mention here.
  const onlyShared = room.deck_ids.filter((id) => !room.studies.some((study) => study.deck_id === id));
  const shareable = (decks ?? []).filter(
    (deck) => deck.is_owner && deck.is_custom && !room.deck_ids.includes(deck.id),
  );
  const unsettled = studies.some((study) => lessonsGone(study, known[study.deck_id] ?? null));

  return (
    <>
      {teacher && !isOnline ? <Banner>{t('classes.editNeedsConnection')}</Banner> : null}
      {error ? <Banner tone="error">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      <View style={styles.section}>
        <Text style={[styles.title, { color: palette.text }]}>{t('classes.studiesTitle')}</Text>
        <Text style={[styles.hint, { color: palette.textMuted }]}>
          {teacher ? t('classes.studiesHintTeacher') : t('classes.studiesHint')}
        </Text>
        {studies.length === 0 ? <Banner>{t('classes.studiesNone')}</Banner> : null}

        {studies.map((study, index) => {
          const all = lessons[study.deck_id] ?? [];
          const name = nameOf(study.deck_id);
          const archived = room.studies.some((item) => item.deck_id === study.deck_id && !item.available);
          const covered = all.filter((lesson) => study.lesson_keys.includes(lesson.key));
          return (
            <Card key={study.deck_id}>
              <View style={styles.study}>
                <View style={styles.studyHead}>
                  <Text style={[styles.studyName, { color: palette.text }]}>{name}</Text>
                  {editable ? (
                    <View style={styles.row}>
                      <Button
                        size="sm"
                        variant="ghost"
                        label="↑"
                        accessibilityLabel={t('classes.moveUp', { title: name })}
                        disabled={index === 0}
                        onPress={() => change(moved(studies, index, -1))}
                      />
                      <Button
                        size="sm"
                        variant="ghost"
                        label="↓"
                        accessibilityLabel={t('classes.moveDown', { title: name })}
                        disabled={index === studies.length - 1}
                        onPress={() => change(moved(studies, index, 1))}
                      />
                      <Button
                        size="sm"
                        variant="ghost"
                        label={t('classes.removeStudy')}
                        accessibilityLabel={`${t('classes.removeStudy')}: ${name}`}
                        onPress={() => change(studies.filter((item) => item !== study))}
                      />
                    </View>
                  ) : null}
                </View>
                {archived ? <Banner tone="info">{t('classes.studyUnavailable')}</Banner> : null}
                {lessonsGone(study, known[study.deck_id] ?? null) ? (
                  <Banner tone="info">{t('classes.lessonsGone')}</Banner>
                ) : null}
                {editable && all.length > 0 ? (
                  <LessonPicker
                    lessons={all}
                    selected={covered.map((lesson) => lesson.key)}
                    onChange={(keys) =>
                      change(studies.map((item) => (item === study ? { ...item, lesson_keys: keys } : item)))
                    }
                  />
                ) : (
                  <Text style={[styles.hint, { color: palette.textMuted }]}>
                    {study.lesson_keys.length === 0
                      ? t('classes.wholeDeck')
                      : covered.length > 0
                        ? covered.map((lesson) => lessonNameOf(lesson, meaningLanguage)).join(', ')
                        : t('decks.lessonCount', { count: study.lesson_keys.length })}
                  </Text>
                )}
              </View>
            </Card>
          );
        })}

        {editable ? (
          <View style={styles.field}>
            <SearchSelect
              label={t('classes.addStudy')}
              multiple={false}
              options={addable.map((deck) => ({
                value: deck.id,
                label: titleOf(deck, meaningLanguage),
                hint: deck.is_owner ? t('home.yours') : undefined,
              }))}
              selected={[]}
              onChange={(values) =>
                values[0] ? change([...studies, { deck_id: values[0], lesson_keys: [] }]) : undefined
              }
              placeholder={t('classes.addStudyPlaceholder')}
              searchPlaceholder={t('stats.deckSearch')}
              noMatches={t('stats.deckNoMatches')}
            />
          </View>
        ) : null}
        {draft !== null ? (
          <View style={styles.row}>
            <Button label={t('common.save')} loading={busy} disabled={unsettled || !isOnline} onPress={save} />
            <Button
              label={t('common.cancel')}
              variant="secondary"
              disabled={busy}
              onPress={() => setDraft(null)}
            />
          </View>
        ) : null}
      </View>

      {decks === null ? <ActivityIndicator color={palette.primary} /> : null}
      {onlyShared.length > 0 || (editable && shareable.length > 0) ? (
        <View style={styles.section}>
          <Text style={[styles.title, { color: palette.text }]}>{t('classes.sharedDecks')}</Text>
          <Text style={[styles.hint, { color: palette.textMuted }]}>{t('classes.sharedDecksHint')}</Text>
          <View style={styles.chips}>
            {onlyShared.map((id) => (
              <View key={id} style={[styles.chip, { backgroundColor: palette.surfaceAlt }]}>
                <Text style={[styles.chipText, { color: palette.text }]}>{nameOf(id)}</Text>
                {editable ? (
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={`${t('decks.stopSharing')}: ${nameOf(id)}`}
                    hitSlop={8}
                    onPress={() => setUnsharing({ id, title: nameOf(id) })}
                  >
                    <Text style={[styles.remove, { color: palette.danger }]}>×</Text>
                  </Pressable>
                ) : null}
              </View>
            ))}
          </View>
          {editable && shareable.length > 0 ? (
            <View style={styles.field}>
              <SearchSelect
                label={t('classes.shareDeck')}
                multiple={false}
                options={shareable.map((deck) => ({ value: deck.id, label: titleOf(deck, meaningLanguage) }))}
                selected={[]}
                onChange={(values) =>
                  values[0] ? void run(() => teaching.shareDeck(room.id, values[0])) : undefined
                }
                placeholder={t('classes.addStudyPlaceholder')}
                searchPlaceholder={t('stats.deckSearch')}
                noMatches={t('stats.deckNoMatches')}
                disabled={busy}
              />
            </View>
          ) : null}
        </View>
      ) : null}

      <ConfirmDialog
        visible={unsharing !== null}
        title={t('decks.stopSharing')}
        message={t('classes.stopSharingConfirm', { title: unsharing?.title ?? '' })}
        confirmLabel={t('decks.stopSharing')}
        destructive
        onCancel={() => setUnsharing(null)}
        onConfirm={() => {
          const deck = unsharing;
          setUnsharing(null);
          if (deck) void run(() => teaching.unshareDeck(room.id, deck.id));
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.md },
  title: { fontSize: 20, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  study: { gap: spacing.md },
  studyHead: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  studyName: { fontSize: 16, fontWeight: '700', flexShrink: 1 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  field: { width: '100%', maxWidth: 420 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  chipText: { fontSize: 14, fontWeight: '600' },
  remove: { fontSize: 18, fontWeight: '800' },
});
