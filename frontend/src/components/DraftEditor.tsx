import React, { useCallback, useMemo, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { lookupLibraryKanji, type KanjiMatch } from '../api/decks';
import { useMeaningLanguages } from '../hooks/useMeaningLanguages';
import { useI18n } from '../i18n';
import {
  addWord,
  changeDrafts,
  changeWord,
  draftKanjiRows,
  draftWordRows,
  knowledgeOf,
  missingKanji,
  putWords,
  removeWords,
  tagWords,
  type EntryRow,
} from '../lib/deckRows';
import {
  draftTags,
  draftWords,
  hasMeaning,
  lessonOfWord,
  newDraft,
  newLesson,
  newWord,
  otherLanguages,
  type DeckDraft,
  type DraftLesson,
  type DraftWord,
} from '../lib/importDraft';
import { languageName as nameOfLanguage } from '../lib/languages';
import type { Schedule } from '../lib/schedule';
import { KANJIBASE_TAGS } from '../lib/tags';
import { spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Dialog from './Dialog';
import { KanjiFields, LessonSelect, WordFields } from './EntryFields';
import LessonListEditor from './LessonListEditor';
import OptionRow from './OptionRow';
import PageBar from './PageBar';
import RowsPage, { useRows } from './RowsPage';
import TagEditor from './TagEditor';
import TagPicker from './TagPicker';
import TextField from './TextField';

/** One CJK ideograph: what a deck's kanji may be (any plane, so 𠮟 too). */
const ONE_KANJI = /^\p{Script=Han}$/u;
/**
 * Kana and signs that look like a kanji, and the kanji meant: ニ (katakana
 * "ni") for 二, ー (the long-vowel mark) for 一… An IME offers both, and they
 * are hard to tell apart on screen.
 */
const LOOKALIKES: Record<string, string> = {
  ニ: '二', ハ: '八', ロ: '口', エ: '工', カ: '力', タ: '夕', ト: '卜', ー: '一', '－': '一', '―': '一', '—': '一',
};

type Props = {
  value: DeckDraft;
  /** KanjiBase's data for the deck's kanji, from the server's reading of it. */
  matches: KanjiMatch[];
  /** The library's primary language: the one `imi` is in. */
  language: string;
  onChange: (value: DeckDraft) => void;
  /** An import being reviewed (default), or a deck of yours being edited. */
  purpose?: 'import' | 'edit';
  /** What is known by now, for a deck that is practised already. */
  schedule?: Schedule | null;
  /** A deck being edited: link its saved words to KanjiBase, one after another. */
  onLinkWords?: (words: DraftWord[]) => void;
  /** More to do with the words picked. */
  actions?: (words: DraftWord[], rows: EntryRow[], done: () => void) => React.ReactNode;
  header?: React.ReactNode;
  footer?: React.ReactNode;
};

type Asking = 'tags' | 'part' | 'parts' | 'word' | 'kanji' | null;

/**
 * A deck being imported or edited, a word or a kanji to a row. A row opens to
 * be edited on its own; rows picked are changed together. All of it is a draft
 * until the page around it saves.
 *
 * For a kanji KanjiBase also has, its readings and meaning can follow
 * KanjiBase's, or be the learner's own, and KanjiBase's words can be taken in.
 */
export default function DraftEditor({ value, matches, language, onChange, purpose = 'import', schedule = null, onLinkWords, actions, header, footer }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  // The newest value, for changes made after a lookup has come back.
  const latest = useRef(value);
  latest.current = value;
  const { drafts, lessons, found } = value;
  // The second language meanings are edited in. A deck can have more; those
  // not shown are kept as they are.
  const [second, setSecond] = useState<string | null>(() => otherLanguages(drafts)[0] ?? null);
  const courseLanguages = useMeaningLanguages();
  const languageName = (code: string) => nameOfLanguage(code, t);
  const languages = [...new Set([language, ...courseLanguages, ...otherLanguages(drafts), ...(second ? [second] : [])])];

  const byKanji = useMemo(() => new Map([...matches, ...found].map((match) => [match.kanji, match])), [matches, found]);
  const known = useMemo(() => knowledgeOf(schedule), [schedule]);
  const rows = useMemo(
    () => ({ words: draftWordRows(value, known, second), kanji: draftKanjiRows(value, byKanji, known) }),
    [value, known, second, byKanji],
  );
  const state = useRows(rows);
  const { tab, shown, chosen, setPicked } = state;
  const ids = new Set(chosen.map((row) => row.key));
  const words = useMemo(() => new Map(drafts.flatMap((draft) => draft.words.map((word) => [word.id, { word, draft }]))), [drafts]);
  const suggestions = useMemo(() => [...new Set([...KANJIBASE_TAGS, ...draftTags(drafts)])], [drafts]);
  const [asking, setAsking] = useState<Asking>(null);
  const [lookupFailed, setLookupFailed] = useState(false);
  const done = () => setPicked(new Set());

  // -- one entry at a time: through the rows as they stood when it was opened ----
  const [open, setOpen] = useState<{ keys: string[]; at: number } | null>(null);
  const openRow = useCallback((row: EntryRow) => setOpen({ keys: shown.map((one) => one.key), at: shown.findIndex((one) => one.key === row.key) }), [shown]);
  const openKey = open?.keys[open.at];
  const openWord = openKey && tab === 'words' ? words.get(openKey) : undefined;
  const openKanji = openKey && tab === 'kanji' ? drafts.find((draft) => draft.id === openKey) : undefined;
  const step = (by: number) => setOpen((now) => now && { ...now, at: now.at + by });

  // -- adding ------------------------------------------------------------------
  const lookUp = async (kanji: string[]): Promise<KanjiMatch[]> => {
    setLookupFailed(false);
    try {
      return await lookupLibraryKanji(kanji, draftWords(latest.current.drafts));
    } catch {
      setLookupFailed(true);
      return [];
    }
  };
  const addOneWord = async (word: DraftWord) => {
    const kanji = missingKanji(latest.current, word.tango);
    const looked = kanji ? await lookUp([kanji]) : [];
    onChange(addWord(latest.current, word, looked));
  };
  const addKanji = async (kanji: string[]) => {
    const looked = await lookUp(kanji);
    const now = latest.current;
    const has = new Set(looked.map((match) => match.kanji));
    const fresh = kanji.filter((one) => !now.drafts.some((draft) => draft.kanji === one));
    onChange({
      ...now,
      drafts: [
        ...now.drafts.filter((draft) => draft.kanji),
        ...fresh.map((one) => ({ ...newDraft(one, null, has.has(one)), words: [] })),
        ...now.drafts.filter((draft) => !draft.kanji),
      ],
      found: [...now.found.filter((match) => !has.has(match.kanji)), ...looked],
    });
    state.setTab('kanji');
    state.setQuery(fresh.length === 1 ? fresh[0] : '');
  };

  // -- the bar for what is picked ----------------------------------------------
  const change = (next: DeckDraft) => {
    onChange(next);
    done();
  };
  const pickedWords = chosen.flatMap((row) => words.get(row.key)?.word ?? []);
  const linkable = pickedWords.filter((word) => word.serverId && !word.kbId);
  const inKanjiBase = chosen.filter((row) => row.kanjibase).length > 0;
  const bulk =
    chosen.length === 0 ? null : (
      <PageBar label={t('rows.picked', { count: chosen.length })}>
        {tab === 'words' ? (
          <>
            {actions?.(pickedWords, chosen, done)}
            <Button size="sm" variant="secondary" label={t('rows.changeTags')} onPress={() => setAsking('tags')} />
            <Button size="sm" variant="secondary" label={t('rows.changePart')} onPress={() => setAsking('part')} />
            {onLinkWords && linkable.length ? (
              <Button size="sm" variant="secondary" label={t('linkWord.linkToKanjiBase')} onPress={() => onLinkWords(linkable)} />
            ) : null}
            <Button size="sm" variant="danger" label={t('common.delete')} onPress={() => change(removeWords(value, ids))} />
          </>
        ) : (
          <>
            <Button size="sm" variant="secondary" label={t('rows.changePart')} onPress={() => setAsking('part')} />
            {inKanjiBase ? (
              <>
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('import.edit.useKanjiBaseAll')}
                  onPress={() => change(changeDrafts(value, ids, (draft) => (byKanji.has(draft.kanji) ? { ...draft, kbReadings: true, kbMeaning: true } : draft)))}
                />
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('import.edit.keepMineAll')}
                  onPress={() => change(changeDrafts(value, ids, (draft) => ({ ...draft, kbReadings: false, kbMeaning: false })))}
                />
                <Button
                  size="sm"
                  variant="secondary"
                  label={t('import.edit.addWordsAll')}
                  onPress={() =>
                    change(changeDrafts(value, ids, (draft) => ({ ...draft, kbWords: (byKanji.get(draft.kanji)?.extra_words ?? []).map((word) => word.kb_entity_id) })))
                  }
                />
              </>
            ) : null}
            <Button
              size="sm"
              variant="danger"
              label={t(purpose === 'edit' ? 'deckEditor.remove' : 'import.edit.leaveOut')}
              onPress={() => change(changeDrafts(value, ids, (draft) => ({ ...draft, leftOut: true })))}
            />
          </>
        )}
        <Button size="sm" variant="ghost" label={t('rows.pickNone')} onPress={done} />
      </PageBar>
    );

  const languageChoice =
    languages.length > 1 ? (
      <View style={styles.bulk}>
        <Text style={[styles.muted, { color: palette.textMuted }]}>{t('import.edit.meaningsIn')}</Text>
        <OptionRow<string>
          size="sm"
          selected={second ?? language}
          onSelect={(code) => setSecond(code === language ? null : code)}
          choices={languages.map((code) => ({
            value: code,
            label: code === language ? languageName(language) : t('import.edit.bothLanguages', { first: languageName(language), second: languageName(code) }),
          }))}
        />
      </View>
    ) : null;
  const shared = { language, second, languageName, lessons, suggestions };
  const putInto = (lesson: string | null, next: DeckDraft = value) =>
    change(tab === 'words' ? putWords(next, ids, lesson) : changeDrafts(next, ids, (draft) => ({ ...draft, lesson })));

  return (
    <>
      <RowsPage
        state={state}
        filters={tab === 'words' ? ['all', ...(schedule ? (['new'] as const) : []), 'kanjibase', 'mine', 'flagged'] : ['all', 'kanjibase', 'mine', 'flagged']}
        onOpen={openRow}
        header={
          <>
            {header}
            {lookupFailed ? <Banner tone="error">{t('import.edit.lookupFailed')}</Banner> : null}
          </>
        }
        tools={
          <>
            <Button size="sm" variant="secondary" label={t('rows.addWord')} onPress={() => setAsking('word')} />
            <Button size="sm" variant="secondary" label={t('import.edit.addKanji')} onPress={() => setAsking('kanji')} />
            <Button size="sm" variant="ghost" label={t('rows.parts', { count: lessons.length })} onPress={() => setAsking('parts')} />
          </>
        }
        footer={
          <>
            {bulk}
            {footer}
          </>
        }
      />

      <Dialog
        wide
        visible={openWord !== undefined || openKanji !== undefined}
        title={openWord ? t('rows.word') : t('rows.kanjiColumn')}
        subtitle={open ? t('rows.placeOf', { at: open.at + 1, count: open.keys.length }) : undefined}
        onClose={() => setOpen(null)}
        footer={
          <>
            <Button variant="secondary" label={t('rows.previous')} disabled={!open || open.at === 0} onPress={() => step(-1)} />
            <Button variant="secondary" label={t('common.next')} disabled={!open || open.at >= open.keys.length - 1} onPress={() => step(1)} />
            <Button label={t('common.done')} onPress={() => setOpen(null)} />
          </>
        }
      >
        {languageChoice}
        {openWord ? (
          <>
            <WordFields
              key={openWord.word.id}
              {...shared}
              word={openWord.word}
              index={0}
              kana={!openWord.draft.kanji}
              onLinkWord={onLinkWords ? (word) => { setOpen(null); onLinkWords([word]); } : undefined}
              onChange={(patch) => onChange(changeWord(latest.current, openWord.word.id, patch))}
              onRemove={() => {
                setOpen(null);
                onChange(removeWords(latest.current, new Set([openWord.word.id])));
              }}
            />
            {Boolean(openWord.word.tango.trim()) !== hasMeaning(openWord.word) ? <Banner tone="error">{t('import.edit.incompleteWord')}</Banner> : null}
            {openWord.draft.kanji ? (
              <View style={styles.bulk}>
                <Text style={[styles.muted, { color: palette.textMuted }]}>{t('rows.underKanji', { kanji: openWord.draft.kanji })}</Text>
                <Button
                  size="sm"
                  variant="ghost"
                  label={t('rows.editKanji', { kanji: openWord.draft.kanji })}
                  onPress={() => {
                    state.setTab('kanji');
                    setOpen({ keys: [openWord.draft.id], at: 0 });
                  }}
                />
              </View>
            ) : null}
          </>
        ) : null}
        {openKanji ? (
          <KanjiFields
            key={openKanji.id}
            {...shared}
            draft={openKanji}
            match={byKanji.get(openKanji.kanji)}
            purpose={purpose}
            onLinkWord={onLinkWords ? (word) => { setOpen(null); onLinkWords([word]); } : undefined}
            onChange={(update) => onChange(changeDrafts(latest.current, new Set([openKanji.id]), update))}
          />
        ) : null}
      </Dialog>

      {asking === 'word' ? <AddWordDialog {...shared} languageChoice={languageChoice} onClose={() => setAsking(null)} onAdd={addOneWord} /> : null}
      {asking === 'kanji' ? (
        <AddKanjiDialog has={(kanji) => drafts.some((draft) => draft.kanji === kanji)} onClose={() => setAsking(null)} onAdd={addKanji} />
      ) : null}
      {asking === 'tags' ? (
        <TagsDialog
          words={pickedWords}
          suggestions={suggestions}
          onClose={() => setAsking(null)}
          onChange={(add, take) => {
            setAsking(null);
            change(tagWords(value, ids, add, take));
          }}
        />
      ) : null}
      {asking === 'part' ? (
        <PartDialog
          lessons={lessons}
          withKanji={tab === 'words' && pickedWords.some((word) => words.get(word.id)?.draft.kanji)}
          onClose={() => setAsking(null)}
          onPut={(lesson) => {
            setAsking(null);
            putInto(lesson);
          }}
          onNew={(name) => {
            setAsking(null);
            const lesson = newLesson(name);
            putInto(lesson.key, { ...value, lessons: [...lessons, lesson] });
          }}
        />
      ) : null}
      <Dialog
        wide
        visible={asking === 'parts'}
        title={t('rows.partsTitle')}
        onClose={() => setAsking(null)}
        footer={<Button label={t('common.done')} onPress={() => setAsking(null)} />}
      >
        <LessonListEditor
          lessons={lessons}
          sizes={sizesOf(value)}
          onChange={(next) => onChange({ ...value, lessons: next })}
          onRemove={(key) => onChange(withoutLesson(value, key))}
        />
      </Dialog>
    </>
  );
}

type Shared = {
  language: string;
  second: string | null;
  languageName: (code: string) => string;
  lessons: DraftLesson[];
  suggestions: string[];
};

function AddWordDialog({ languageChoice, onAdd, onClose, ...shared }: Shared & { languageChoice: React.ReactNode; onAdd: (word: DraftWord) => Promise<void>; onClose: () => void }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [word, setWord] = useState(() => newWord());
  const [busy, setBusy] = useState(false);
  const ready = Boolean(word.tango.trim()) && hasMeaning(word);
  return (
    <Dialog
      wide
      visible
      title={t('rows.addWord')}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" label={t('common.cancel')} onPress={onClose} />
          <Button
            label={t('rows.add')}
            disabled={!ready}
            loading={busy}
            onPress={() => {
              setBusy(true);
              void onAdd(word).then(onClose);
            }}
          />
        </>
      }
    >
      {languageChoice}
      <WordFields
        {...shared}
        word={word}
        index={0}
        kana={!/\p{Script=Han}/u.test(word.tango)}
        onChange={(patch) => setWord((now) => ({ ...now, ...patch }))}
        onRemove={() => setWord(newWord())}
      />
      <Text style={[styles.muted, { color: palette.textMuted }]}>{t('rows.addWordHint')}</Text>
    </Dialog>
  );
}

function AddKanjiDialog({ has, onAdd, onClose }: { has: (kanji: string) => boolean; onAdd: (kanji: string[]) => Promise<void>; onClose: () => void }) {
  const { t } = useI18n();
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  // What the learner probably meant, when they typed a look-alike (ニ for 二).
  const [meant, setMeant] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const add = async (typed: string) => {
    const characters = [...typed.normalize('NFKC').replace(/\s+/g, '')];
    setMeant(null);
    if (characters.length === 0) return setError(t('import.edit.notOneKanji'));
    if (!characters.every((one) => ONE_KANJI.test(one))) {
      const fixed = characters.map((one) => LOOKALIKES[one] ?? one);
      if (fixed.every((one) => ONE_KANJI.test(one))) {
        setMeant(fixed.join(''));
        return setError(t('import.edit.lookalike', { typed: characters.join(''), kanji: fixed.join('') }));
      }
      return setError(t('import.edit.notKanji', { typed: characters.filter((one) => !ONE_KANJI.test(one)).join('') }));
    }
    const fresh = [...new Set(characters)].filter((one) => !has(one));
    if (fresh.length === 0) return setError(t('import.edit.alreadyThere', { kanji: characters.join('') }));
    setBusy(true);
    await onAdd(fresh);
    onClose();
  };

  return (
    <Dialog
      visible
      title={t('import.edit.addKanji')}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" label={t('common.cancel')} onPress={onClose} />
          <Button label={t('rows.add')} loading={busy} onPress={() => void add(text)} />
        </>
      }
    >
      <TextField
        label={t('import.edit.addKanjiPlaceholder')}
        value={text}
        onChangeText={(next) => {
          setText(next);
          setError(null);
          setMeant(null);
        }}
        onSubmitEditing={() => void add(text)}
        maxLength={20}
        autoFocus
      />
      {error ? <Banner tone="error">{error}</Banner> : null}
      {meant ? <Button size="sm" variant="secondary" label={t('import.edit.addInstead', { kanji: meant })} onPress={() => void add(meant)} /> : null}
    </Dialog>
  );
}

function TagsDialog({ words, suggestions, onChange, onClose }: { words: DraftWord[]; suggestions: string[]; onChange: (add: string[], take: string[]) => void; onClose: () => void }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [add, setAdd] = useState<string[]>([]);
  const [take, setTake] = useState<string[]>([]);
  const counts = new Map<string, number>();
  for (const tag of words.flatMap((word) => word.labels)) counts.set(tag, (counts.get(tag) ?? 0) + 1);
  const label = [styles.label, { color: palette.text }];
  return (
    <Dialog
      visible
      title={t('rows.changeTags')}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" label={t('common.cancel')} onPress={onClose} />
          <Button label={t('rows.apply', { count: words.length })} disabled={add.length + take.length === 0} onPress={() => onChange(add, take)} />
        </>
      }
    >
      <Text style={label}>{t('rows.tagsAdd')}</Text>
      <TagEditor tags={add} onChange={setAdd} suggestions={suggestions} of={t('rows.picked', { count: words.length })} />
      {counts.size ? (
        <>
          <Text style={label}>{t('rows.tagsTake')}</Text>
          <TagPicker tags={[...counts].map(([tag, count]) => ({ tag, count }))} selected={take} onChange={setTake} />
        </>
      ) : null}
    </Dialog>
  );
}

function PartDialog({ lessons, withKanji, onPut, onNew, onClose }: { lessons: DraftLesson[]; withKanji: boolean; onPut: (lesson: string | null) => void; onNew: (name: string) => void; onClose: () => void }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [name, setName] = useState('');
  return (
    <Dialog visible title={t('rows.changePart')} onClose={onClose}>
      {withKanji ? <Text style={[styles.muted, { color: palette.textMuted }]}>{t('rows.partHint')}</Text> : null}
      {lessons.length ? <LessonSelect lessons={lessons} value={undefined} onChange={onPut} label={t('lessons.choose')} /> : null}
      <TextField label={t('rows.newPart')} value={name} onChangeText={setName} maxLength={128} />
      <Button label={t('rows.putIntoNew')} disabled={!name.trim()} onPress={() => onNew(name.trim())} />
    </Dialog>
  );
}

function sizesOf({ drafts }: DeckDraft): Map<string, { kanji: number; words: number }> {
  const sizes = new Map<string, { kanji: number; words: number }>();
  const count = (key: string | null, what: 'kanji' | 'words') => {
    if (!key) return;
    const size = sizes.get(key) ?? { kanji: 0, words: 0 };
    size[what] += 1;
    sizes.set(key, size);
  };
  for (const draft of drafts.filter((one) => !one.leftOut)) {
    if (draft.kanji) count(draft.lesson, 'kanji');
    for (const word of draft.words) count(lessonOfWord(draft, word), 'words');
  }
  return sizes;
}

/** Its kanji and words are then in no lesson; nothing else is lost. */
const withoutLesson = (value: DeckDraft, key: string): DeckDraft => ({
  ...value,
  lessons: value.lessons.filter((lesson) => lesson.key !== key),
  drafts: value.drafts.map((draft) => ({
    ...draft,
    lesson: draft.lesson === key ? null : draft.lesson,
    words: draft.words.map((word) => (word.lesson === key ? { ...word, lesson: null } : word)),
  })),
});

const styles = StyleSheet.create({
  bulk: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  muted: { fontSize: 14, lineHeight: 21 },
  label: { fontSize: 14, fontWeight: '700' },
});
