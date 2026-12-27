import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { useFocus } from '../context/FocusContext';
import { useNetwork } from '../context/NetworkContext';
import { useSync } from '../context/SyncContext';
import { useDeal } from '../hooks/useDeal';
import { usePreference } from '../hooks/usePreference';
import { useSetups } from '../hooks/useSetups';
import { useStartPlan } from '../hooks/useStartPlan';
import { useI18n, type TranslationKey } from '../i18n';
import { spanOf } from '../lib/characters';
import { unitsOf, unitTitle } from '../lib/deckUnits';
import { languageName, titleOf } from '../lib/languages';
import {
  askable,
  classCovers,
  DECK_FILTERS,
  exercisesOf,
  isDeckFilter,
  mostQuestions,
  setupToOpen,
  sourcesOfPlan,
  toggleExercise,
  type DeckFilter,
  type PlanContext,
} from '../lib/practicePlan';
import type { PracticeSetup, SavedSetup, UnitRef } from '../lib/preferences';
import { countTags } from '../lib/tags';
import type { Deal, Library } from '../lib/today';
import { deckVocab } from '../offline/generators';
import { radius, spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import CountPicker from './CountPicker';
import DeckChooser from './DeckChooser';
import Dialog from './Dialog';
import ExerciseList from './ExerciseList';
import OptionRow from './OptionRow';
import TagPicker from './TagPicker';
import TextField from './TextField';

const STEPS = ['exercises', 'what', 'count'] as const;
type Step = (typeof STEPS)[number];
const STEP_TITLES: Record<Step, TranslationKey> = {
  exercises: 'practice.stepExercises',
  what: 'practice.stepWhat',
  count: 'practice.stepCount',
};
const FILTER_TITLES: Record<DeckFilter, TranslationKey> = {
  known: 'practice.filterKnown',
  mine: 'practice.filterMine',
  kanjibase: 'practice.filterKanjiBase',
};
const FILTER_HINTS: Record<DeckFilter, TranslationKey> = {
  known: 'practice.filterKnownHint',
  mine: 'practice.filterMineHint',
  kanjibase: 'practice.filterKanjiBaseHint',
};

type Props = {
  visible: boolean;
  onClose: () => void;
  /** Opens on these decks instead of the ones picked last. */
  decks?: UnitRef[];
  /** Changes a saved setup instead of starting one. */
  editing?: SavedSetup;
};

/**
 * Practice put together by hand, one question at a time: which exercises, out
 * of which decks, narrowed to what, and how many. What was chosen last is
 * remembered for each class and for all study, on every device, and any step
 * can be gone to, so starting again is one tap.
 */
export default function CustomPracticeDialog({ visible, onClose, ...asked }: Props) {
  const { t } = useI18n();
  return (
    <Dialog
      wide
      visible={visible}
      title={asked.editing ? asked.editing.name : t('practice.custom')}
      onClose={onClose}
      headerAction={<Button size="sm" variant="ghost" label={t('common.close')} onPress={onClose} />}
    >
      {visible ? <Remembered onClose={onClose} {...asked} /> : null}
    </Dialog>
  );
}

function Remembered(props: Omit<Props, 'visible'>) {
  const { palette } = useTheme();
  const { focused } = useFocus();
  const { version } = useSync();
  const read = useDeal();
  const room = focused ?? null;
  const [saved, save] = usePreference(focused === undefined ? null : (`practice:${room?.id ?? 'all'}` as const));
  const [library, setLibrary] = useState<(Deal & Library) | null>(null);
  useEffect(() => {
    if (!read) return;
    let cancelled = false;
    void read(1).then((next) => !cancelled && setLibrary(next));
    return () => {
      cancelled = true;
    };
  }, [read, version]);
  if (!library || saved === undefined) return <ActivityIndicator color={palette.primary} />;

  const opened = props.editing?.setup ?? setupToOpen(saved, library.room);
  return (
    <Wizard
      // The class can go on while this is open: then it opens on what it is at now.
      key={JSON.stringify(classCovers(library.room))}
      {...props}
      library={library}
      start={props.decks ? { ...opened, decks: props.decks } : opened}
      onUsed={(setup) => save({ setup, class_covers: classCovers(library.room) })}
    />
  );
}

type WizardProps = Omit<Props, 'visible' | 'decks'> & {
  library: Deal & Library;
  start: PracticeSetup;
  onUsed: (setup: PracticeSetup) => void;
};

function Wizard({ onClose, editing, library, start, onUsed }: WizardProps) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { isOnline } = useNetwork();
  const { classrooms } = useFocus();
  const { room, learning, decks } = library;
  const [own] = usePreference(room ? (`classDecks:${room.id}` as const) : null);
  const startPlan = useStartPlan();
  const setups = useSetups();
  const [step, setStep] = useState<Step>('exercises');
  const [setup, setSetup] = useState<PracticeSetup>(start);
  const [name, setName] = useState(editing?.name ?? '');
  const [naming, setNaming] = useState(editing !== undefined);
  const change = (patch: Partial<PracticeSetup>) => {
    const next = { ...setup, ...patch };
    setSetup(next);
    if (!editing) onUsed(next);
  };

  const { schedule } = library;
  const context: PlanContext = { decks, room, learning, schedule };
  const sources = useMemo(() => sourcesOfPlan(setup, { decks, room, learning }), [setup, decks, room, learning]);
  const items = useMemo(() => askable(setup, context, meaningLanguage), [setup, decks, room, learning, schedule, meaningLanguage]); // eslint-disable-line react-hooks/exhaustive-deps
  const most = mostQuestions(setup, items);
  const tags = useMemo(
    () => countTags(sources.flatMap(({ deck, pool }) => deckVocab(deck, { ...pool, maxLevel: setup.readable ? 0 : undefined, language: meaningLanguage }))),
    [sources, setup.readable, meaningLanguage],
  );

  const exercises = exercisesOf(setup);
  const names = exercises.map((exercise) => t(exercise.labelKey)).join(' + ');
  const deckNames = useMemo(() => {
    if (setup.decks === 'active') return t('practice.activeDecks');
    if (setup.decks === 'class') return t('practice.whereClassIs');
    if (isDeckFilter(setup.decks)) return t(FILTER_TITLES[setup.decks]);
    const titles = setup.decks.flatMap((ref) => {
      const deck = decks.find((one) => one.id === ref.deck_id);
      const unit = deck && ref.lesson !== null ? unitsOf(deck, deck.id).find((one) => one.ref.lesson === ref.lesson) : undefined;
      return unit ? [unitTitle(unit, meaningLanguage)] : deck && ref.lesson === null ? [titleOf(deck, meaningLanguage)] : [];
    });
    return titles.length > 2 ? t('practice.deckCount', { first: titles[0], count: titles.length - 1 }) : titles.join(', ');
  }, [setup.decks, decks, meaningLanguage, t]);

  /** What the class is at, in words, for the choice that follows it. */
  const classIsAt = useMemo(() => {
    const at = sourcesOfPlan({ decks: 'class' }, { decks, room, learning });
    return (
      at
        .map(({ deck, pool }) => {
          const lessons = (deck.lessons ?? []).filter((lesson) => pool.lessonKeys?.includes(lesson.key));
          const part = pool.characters ? spanOf(pool.characters, deck.lessons?.flatMap((lesson) => lesson.kanji)) : lessons.map((lesson) => lesson.name).join(', ');
          return [titleOf(deck, meaningLanguage), part].filter(Boolean).join(': ');
        })
        .join(' · ') || null
    );
  }, [decks, room, learning, meaningLanguage]);

  const ready = most > 0;
  const byFilter = isDeckFilter(setup.decks);
  const go = () => {
    onUsed(setup);
    onClose();
    startPlan(setup);
  };
  const saveIt = () => {
    setups.keep({ id: editing?.id, name: name.trim(), setup });
    if (editing) onClose();
    else setNaming(false);
  };
  const at = STEPS.indexOf(step);
  const text = [styles.hint, { color: palette.textMuted }];

  return (
    <View style={styles.wizard}>
      <View style={styles.steps} accessibilityRole="tablist">
        {STEPS.map((one, index) => (
          <Pressable
            key={one}
            accessibilityRole="tab"
            accessibilityLabel={t(STEP_TITLES[one])}
            aria-selected={one === step}
            onPress={() => setStep(one)}
            style={[styles.step, { borderColor: index <= at ? palette.primary : palette.border }]}
          >
            <Text style={[styles.stepText, { color: one === step ? palette.primary : palette.textMuted }]}>
              {index + 1} · {t(STEP_TITLES[one])}
            </Text>
          </Pressable>
        ))}
      </View>
      <Text style={text} testID="practice-summary">
        {t('practice.summary', { exercises: names, decks: deckNames || t('practice.noDecksYet'), count: Math.min(setup.count, most) })}
      </Text>

      {step === 'exercises' ? (
        <>
          <Text style={text}>{t('practice.severalExercises')}</Text>
          <ExerciseList
            several
            chosen={setup.exercises}
            onChoose={(key) => key && change({ exercises: toggleExercise(setup.exercises, key) })}
            options={setup.options ?? {}}
            onOptions={(options) => change({ options })}
          />
          {exercises.length > 1 ? (
            <OptionRow<'turns' | 'every'>
              size="sm"
              selected={setup.every ? 'every' : 'turns'}
              onSelect={(value) => change({ every: value === 'every' })}
              choices={[
                { value: 'turns', label: t('practice.byTurns') },
                { value: 'every', label: t('practice.inEvery') },
              ]}
            />
          ) : null}
        </>
      ) : null}

      {step === 'what' ? (
        <OptionRow<'decks' | 'filter'>
          size="sm"
          selected={byFilter ? 'filter' : 'decks'}
          onSelect={(value) => change({ decks: value === 'filter' ? 'known' : room ? 'class' : 'active' })}
          choices={[
            { value: 'decks', label: t('practice.fromDecks') },
            { value: 'filter', label: t('practice.byFilter') },
          ]}
        />
      ) : null}

      {step === 'what' && isDeckFilter(setup.decks) ? (
        <>
          <OptionRow<DeckFilter>
            size="sm"
            selected={setup.decks}
            onSelect={(value) => change({ decks: value })}
            choices={DECK_FILTERS.map((value) => ({ value, label: t(FILTER_TITLES[value]) }))}
          />
          <Text style={text}>{t(FILTER_HINTS[setup.decks])}</Text>
        </>
      ) : null}

      {step === 'what' && !byFilter ? (
        decks.length === 0 ? (
          <Banner>{t(room ? 'practice.classHasNoDecks' : isOnline ? 'home.noDecks' : 'practice.offlineOnlySaved')}</Banner>
        ) : (
          <DeckChooser
            decks={decks}
            room={room}
            rooms={classrooms ?? []}
            own={own ?? null}
            learning={learning}
            chosen={setup.decks}
            now={sources.flatMap(({ deck, pool }) => (pool.characters ? [] : (pool.lessonKeys ?? [null]).map((lesson) => ({ deck_id: deck.id, lesson }))))}
            onChange={(chosen) => change({ decks: chosen })}
            classIsAt={classIsAt}
          />
        )
      ) : null}

      {step === 'what' ? (
        <>
          <OptionRow<'all' | 'readable'>
            size="sm"
            selected={setup.readable ? 'readable' : 'all'}
            onSelect={(value) => change({ readable: value === 'readable' })}
            choices={[
              { value: 'all', label: t('practice.wordsAll') },
              { value: 'readable', label: t('practice.wordsReadable') },
            ]}
          />
          <Text style={text}>{t(setup.readable ? 'practice.wordsReadableHint' : 'practice.wordsAllHint')}</Text>
        </>
      ) : null}
      {step === 'what' ? (
        tags.length > 0 || setup.labels?.length ? (
          <>
            <Text style={text}>{t(setup.labels?.length ? 'tags.someHint' : 'tags.anyHint')}</Text>
            <TagPicker tags={tags} selected={setup.labels ?? []} onChange={(labels) => change({ labels })} />
          </>
        ) : (
          <Text style={text}>{t('practice.nothingToNarrow')}</Text>
        )
      ) : null}

      {step === 'count' ? (
        <>
          <CountPicker count={setup.count} onChange={(count) => change({ count })} />
          <Text style={text}>{t('practice.most', { count: most })}</Text>
          {naming ? (
            <View style={styles.save}>
              <View style={styles.name}>
                <TextField label={t('setups.name')} value={name} onChangeText={setName} maxLength={64} autoFocus={!editing} />
              </View>
              <Button variant="secondary" label={t('common.save')} disabled={!name.trim() || !ready} onPress={saveIt} />
            </View>
          ) : (
            <View style={styles.row}>
              <Button size="sm" variant="ghost" label={t('setups.save')} disabled={!ready || setups.full} onPress={() => setNaming(true)} />
              {setups.justKept ? <Text style={text}>{t('setups.saved', { name: setups.justKept })}</Text> : null}
            </View>
          )}
        </>
      ) : null}

      {!ready && step !== 'exercises' ? (
        <Banner>
          {sources.length === 0 ? t('practice.pickFirst') : t('practice.noneInLanguage', { language: languageName(meaningLanguage, t) })}
        </Banner>
      ) : null}
      <View style={styles.footer}>
        {at > 0 ? <Button variant="secondary" label={t('common.back')} onPress={() => setStep(STEPS[at - 1])} /> : null}
        {step !== 'count' ? (
          <Button variant={ready && !editing ? 'secondary' : 'primary'} label={t('common.next')} onPress={() => setStep(STEPS[at + 1])} />
        ) : null}
        {editing ? null : <Button label={t('practice.start')} disabled={!ready} onPress={go} />}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wizard: { gap: spacing.lg },
  steps: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  step: { flexGrow: 1, borderBottomWidth: 3, paddingVertical: spacing.xs, borderRadius: radius.sm },
  stepText: { fontSize: 13, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20, flexShrink: 1 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.md },
  save: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', gap: spacing.md },
  name: { flexGrow: 1, flexShrink: 0, flexBasis: 220, maxWidth: '100%' },
  footer: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'flex-end', gap: spacing.sm },
});
