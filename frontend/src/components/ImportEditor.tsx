import React, { useMemo, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { lookupLibraryKanji, type KanjiMatch } from "../api/decks";
import { useI18n } from "../i18n";
import {
  differs,
  draftTags,
  draftWords,
  hasMeaning,
  joinReadings,
  lessonOfWord,
  newDraft,
  newLesson,
  newWord,
  secondLanguage,
  usesSecondLanguage,
  type DeckDraft,
  type Draft,
  type DraftLesson,
  type DraftWord,
} from "../lib/importDraft";
import { KANJIBASE_TAGS, tagName } from "../lib/tags";
import { radius, spacing, useTheme } from "../theme";
import Button from "./Button";
import Checkbox from "./Checkbox";
import OptionRow from "./OptionRow";
import TagEditor from "./TagEditor";
import { Badge, Tag } from "./TaskCard";
import TextField from "./TextField";

/** One CJK ideograph: what a deck's kanji may be (any plane, so 𠮟 too). */
const ONE_KANJI = /^\p{Script=Han}$/u;
/**
 * Kana and signs that look like a kanji, and the kanji meant: ニ (katakana
 * "ni") for 二, ー (the long-vowel mark) for 一… An IME offers both, and they
 * are hard to tell apart on screen.
 */
const LOOKALIKES: Record<string, string> = {
  ニ: "二",
  ハ: "八",
  ロ: "口",
  エ: "工",
  カ: "力",
  タ: "夕",
  ト: "卜",
  ー: "一",
  "－": "一",
  "―": "一",
  "—": "一",
};

/** Kanji shown per page: a long file can have hundreds. */
const PAGE = 20;
/** KanjiBase words listed before "show all". */
const WORDS_SHOWN = 6;

type Filter = "all" | "kanjibase" | "differs" | "notInKanjiBase" | "kana";
/** Which lesson is shown: every one, a lesson's key, or what is in none. */
type LessonFilter = string;
const ALL_LESSONS = "*all";
const NO_LESSON = "*none";

type Props = {
  value: DeckDraft;
  /** KanjiBase's data for the deck's kanji, from the server's reading of it. */
  matches: KanjiMatch[];
  /** The library's primary language: the one `imi` is in. */
  language: string;
  onChange: (value: DeckDraft) => void;
  /** An import being reviewed (default), or a deck of yours being edited. */
  purpose?: "import" | "edit";
};

/**
 * The deck about to be imported (or one being edited), every kanji editable
 * in place.
 *
 * For a kanji KanjiBase (the library) also has, its data stands next to the
 * deck's: readings and meaning can follow KanjiBase's — kept up to date with
 * it — or be the learner's own, typed into the fields (KanjiBase's can be
 * copied in to start from). KanjiBase's words the deck lacks can be ticked in.
 * Every kanji's words can be corrected, added or removed, given tags and a
 * meaning in a second language; kanji can be added (and are looked up in
 * KanjiBase) or left out; and the deck can be arranged into lessons.
 */
export default function ImportEditor({
  value,
  matches,
  language,
  onChange,
  purpose = "import",
}: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { drafts, lessons, found } = value;
  // The newest value, for changes made after a lookup has come back.
  const latest = useRef(value);
  latest.current = value;

  const [filter, setFilter] = useState<Filter>("all");
  const [lessonFilter, setLessonFilter] = useState<LessonFilter>(ALL_LESSONS);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [showSecond, setShowSecond] = useState(() =>
    usesSecondLanguage(drafts),
  );
  const second = secondLanguage(language);

  const allMatches = useMemo(() => [...matches, ...found], [matches, found]);
  const byKanji = useMemo(
    () => new Map(allMatches.map((match) => [match.kanji, match])),
    [allMatches],
  );
  const counts = useMemo(() => {
    const kanji = drafts.filter((draft) => draft.kanji);
    return {
      all: drafts.length,
      kanjibase: kanji.filter((draft) => byKanji.has(draft.kanji)).length,
      differs: kanji.filter((draft) => differs(byKanji.get(draft.kanji)))
        .length,
      notInKanjiBase: kanji.filter((draft) => !byKanji.has(draft.kanji)).length,
      kana: drafts.filter((draft) => !draft.kanji).length,
    };
  }, [drafts, byKanji]);

  /** The lesson a filter stands for: `undefined` for every lesson, `null` for none. */
  const onlyLesson: string | null | undefined =
    lessons.length === 0 || lessonFilter === ALL_LESSONS
      ? undefined
      : lessonFilter === NO_LESSON
        ? null
        : lessonFilter;
  const inLesson = (draft: Draft) =>
    onlyLesson === undefined ||
    (draft.kanji
      ? draft.lesson === onlyLesson
      : draft.words.some((word) => word.lesson === onlyLesson));

  const query = search.trim();
  const shown = drafts.filter((draft) => {
    const match = byKanji.get(draft.kanji);
    const passes =
      filter === "all" ||
      (filter === "kanjibase" && Boolean(match)) ||
      (filter === "differs" && differs(match)) ||
      (filter === "notInKanjiBase" && Boolean(draft.kanji) && !match) ||
      (filter === "kana" && !draft.kanji);
    if (!passes || !inLesson(draft)) return false;
    if (!query) return true;
    return (
      draft.kanji.includes(query) ||
      draft.imi.includes(query) ||
      Object.values(draft.meanings).some((text) => text.includes(query)) ||
      draft.words.some(
        (word) =>
          word.tango.includes(query) ||
          word.imi.includes(query) ||
          Object.values(word.meanings).some((text) => text.includes(query)) ||
          word.labels.some(
            (tag) => tag.includes(query) || tagName(tag, t).includes(query),
          ),
      )
    );
  });
  const pages = Math.max(1, Math.ceil(shown.length / PAGE));
  const current = Math.min(page, pages - 1);
  const visible = shown.slice(current * PAGE, current * PAGE + PAGE);

  //-- Tags offered while typing one: KanjiBase's labels and every tag in use.
  const suggestions = useMemo(
    () => [...new Set([...KANJIBASE_TAGS, ...draftTags(drafts)])],
    [drafts],
  );
  const [newKanji, setNewKanji] = useState("");
  const [addError, setAddError] = useState<string | null>(null);
  //-- What the learner probably meant, when they typed a look-alike (ニ for 二).
  const [meant, setMeant] = useState<string | null>(null);
  const [looking, setLooking] = useState(false);
  const hasKana = drafts.some((draft) => !draft.kanji);
  /** Where something added goes: the lesson being looked at, if one is. */
  const lessonForNew = onlyLesson ?? null;

  const setDrafts = (next: Draft[]) =>
    onChange({ ...latest.current, drafts: next });
  const setLessons = (next: DraftLesson[]) =>
    onChange({ ...latest.current, lessons: next });

  const addKanji = async (typed: string) => {
    const text = typed.normalize("NFKC").replace(/\s+/g, "");
    setMeant(null);
    if (!text) {
      setAddError(t("import.edit.notOneKanji"));
      return;
    }
    const characters = [...text];
    if (!characters.every((character) => ONE_KANJI.test(character))) {
      const fixed = characters.map(
        (character) => LOOKALIKES[character] ?? character,
      );
      if (fixed.every((character) => ONE_KANJI.test(character))) {
        setAddError(
          t("import.edit.lookalike", { typed: text, kanji: fixed.join("") }),
        );
        setMeant(fixed.join(""));
      } else {
        const wrong = characters
          .filter((character) => !ONE_KANJI.test(character))
          .join("");
        setAddError(t("import.edit.notKanji", { typed: wrong }));
      }
      return;
    }
    const fresh = [...new Set(characters)].filter(
      (kanji) => !drafts.some((draft) => draft.kanji === kanji),
    );
    if (fresh.length === 0) {
      setAddError(t("import.edit.alreadyThere", { kanji: text }));
      return;
    }
    setAddError(null);
    setLooking(true);
    // What KanjiBase has for them: readings, meaning and words to offer.
    let looked: KanjiMatch[] = [];
    try {
      looked = await lookupLibraryKanji(fresh, draftWords(drafts));
    } catch {
      setAddError(t("import.edit.lookupFailed"));
    } finally {
      setLooking(false);
    }
    const now = latest.current;
    const known = new Set(looked.map((match) => match.kanji));
    const added = fresh
      .filter((kanji) => !now.drafts.some((draft) => draft.kanji === kanji))
      .map((kanji) => newDraft(kanji, lessonForNew, known.has(kanji)));
    const kanjiDrafts = now.drafts.filter((draft) => draft.kanji);
    const kana = now.drafts.filter((draft) => !draft.kanji);
    onChange({
      ...now,
      drafts: [...kanjiDrafts, ...added, ...kana],
      found: [
        ...now.found.filter((match) => !known.has(match.kanji)),
        ...looked,
      ],
    });
    setNewKanji("");
    // Show them straight away, whatever filter or page was on.
    setFilter("all");
    setSearch(added.length === 1 ? added[0].kanji : "");
    setPage(added.length === 1 ? 0 : Number.MAX_SAFE_INTEGER);
  };

  const addKanaSection = () => {
    setDrafts([...drafts, newDraft("", lessonForNew)]);
    setFilter("kana");
    setSearch("");
    setPage(0);
  };

  const update = (id: string, change: (draft: Draft) => Draft) =>
    setDrafts(
      latest.current.drafts.map((draft) =>
        draft.id === id ? change(draft) : draft,
      ),
    );

  const everywhere = (mode: "kanjibase" | "mine" | "words" | "noWords") =>
    setDrafts(
      drafts.map((draft) => {
        const match = byKanji.get(draft.kanji);
        if (!match) return draft;
        if (mode === "kanjibase")
          return { ...draft, kbReadings: true, kbMeaning: true };
        if (mode === "mine")
          return { ...draft, kbReadings: false, kbMeaning: false };
        if (mode === "words")
          return {
            ...draft,
            kbWords: match.extra_words.map((word) => word.kb_entity_id),
          };
        return { ...draft, kbWords: [] };
      }),
    );

  /** Every kanji shown (all pages), and the words without kanji shown, into one lesson. */
  const putShownInto = (lesson: string | null) => {
    const ids = new Set(shown.map((draft) => draft.id));
    setDrafts(
      drafts.map((draft) => {
        if (!ids.has(draft.id)) return draft;
        if (draft.kanji) return { ...draft, lesson };
        return {
          ...draft,
          words: draft.words.map((word) =>
            onlyLesson === undefined || word.lesson === onlyLesson
              ? { ...word, lesson }
              : word,
          ),
        };
      }),
    );
    if (onlyLesson !== undefined) setLessonFilter(lesson ?? NO_LESSON);
  };

  const choices: { value: Filter; label: string }[] = [
    { value: "all", label: t("import.edit.filterAll", { count: counts.all }) },
    {
      value: "kanjibase",
      label: t("import.edit.filterKanjiBase", { count: counts.kanjibase }),
    },
    {
      value: "differs",
      label: t("import.edit.filterDiffers", { count: counts.differs }),
    },
    {
      value: "notInKanjiBase",
      label: t("import.edit.filterNotInKanjiBase", {
        count: counts.notInKanjiBase,
      }),
    },
    ...(counts.kana
      ? [
          {
            value: "kana" as Filter,
            label: t("import.edit.filterKana", { count: counts.kana }),
          },
        ]
      : []),
  ];
  const languageName = (code: string) =>
    code === "cs"
      ? t("import.edit.lang.cs")
      : code === "en"
        ? t("import.edit.lang.en")
        : code;

  return (
    <View style={styles.wrapper}>
      <Text style={[styles.muted, { color: palette.textMuted }]}>
        {purpose === "edit"
          ? t("deckEditor.explain")
          : t("import.edit.explain")}
      </Text>

      {/* -- meanings in one language or two ------------------------------ */}
      <View style={styles.bulk}>
        <Text style={[styles.label, { color: palette.textMuted }]}>
          {t("import.edit.meaningsIn")}
        </Text>
        <OptionRow<"one" | "both">
          size="sm"
          selected={showSecond ? "both" : "one"}
          onSelect={(choice) => setShowSecond(choice === "both")}
          choices={[
            { value: "one", label: languageName(language) },
            {
              value: "both",
              label: t("import.edit.bothLanguages", {
                first: languageName(language),
                second: languageName(second),
              }),
            },
          ]}
        />
      </View>

      {/* -- lessons --------------------------------------------------------- */}
      <LessonsPanel
        value={value}
        onLessons={setLessons}
        onChange={onChange}
        onRemoved={() => setLessonFilter(ALL_LESSONS)}
      />

      <View style={styles.toolbar}>
        <OptionRow<Filter>
          size="sm"
          selected={filter}
          onSelect={(choice) => {
            setFilter(choice);
            setPage(0);
          }}
          choices={choices}
        />
        {lessons.length ? (
          <OptionRow<LessonFilter>
            size="sm"
            selected={lessonFilter}
            onSelect={(choice) => {
              setLessonFilter(choice);
              setPage(0);
            }}
            choices={[
              { value: ALL_LESSONS, label: t("lessons.filterAll") },
              ...lessons.map((lesson, index) => ({
                value: lesson.key,
                label: lesson.name.trim() || String(index + 1),
              })),
              { value: NO_LESSON, label: t("lessons.noLesson") },
            ]}
          />
        ) : null}
        <View style={styles.search}>
          <TextField
            value={search}
            onChangeText={(text) => {
              setSearch(text);
              setPage(0);
            }}
            placeholder={t("import.edit.search")}
            accessibilityLabel={t("import.edit.search")}
            style={styles.compact}
          />
        </View>
      </View>

      {counts.kanjibase ? (
        <View style={styles.bulk}>
          <Text style={[styles.label, { color: palette.textMuted }]}>
            {t("import.edit.everyKanji")}
          </Text>
          <Button
            size="sm"
            variant="secondary"
            label={t("import.edit.useKanjiBaseAll")}
            onPress={() => everywhere("kanjibase")}
          />
          <Button
            size="sm"
            variant="secondary"
            label={t("import.edit.keepMineAll")}
            onPress={() => everywhere("mine")}
          />
          <Button
            size="sm"
            variant="secondary"
            label={t("import.edit.addWordsAll")}
            onPress={() => everywhere("words")}
          />
          <Button
            size="sm"
            variant="secondary"
            label={t("import.edit.noWordsAll")}
            onPress={() => everywhere("noWords")}
          />
        </View>
      ) : null}

      {lessons.length && shown.length ? (
        <View style={styles.bulk}>
          <Text style={[styles.label, { color: palette.textMuted }]}>
            {t("lessons.putShown", { count: shown.length })}
          </Text>
          <LessonSelect
            lessons={lessons}
            value={undefined}
            onChange={putShownInto}
            label={t("lessons.putShown", { count: shown.length })}
          />
        </View>
      ) : null}

      <View style={styles.sectionAddRow}>
        <TextInput
          value={newKanji}
          onChangeText={(text) => {
            setNewKanji(text);
            setAddError(null);
            setMeant(null);
          }}
          onSubmitEditing={() => void addKanji(newKanji)}
          placeholder={t("import.edit.addKanjiPlaceholder")}
          placeholderTextColor={palette.textMuted}
          accessibilityLabel={t("import.edit.addKanjiPlaceholder")}
          maxLength={20}
          style={[
            styles.input,
            styles.kanjiInput,
            {
              color: palette.text,
              backgroundColor: palette.surfaceAlt,
              borderColor: palette.border,
            },
          ]}
        />
        <Button
          size="sm"
          variant="secondary"
          label={
            looking ? t("import.edit.lookingUp") : t("import.edit.addKanji")
          }
          disabled={looking}
          onPress={() => void addKanji(newKanji)}
        />
        {!hasKana ? (
          <Button
            size="sm"
            variant="secondary"
            label={t("import.edit.addKana")}
            onPress={addKanaSection}
          />
        ) : null}
      </View>
      {addError ? (
        <View style={styles.bulk}>
          <Text style={[styles.small, { color: palette.danger }]}>
            {addError}
          </Text>
          {meant ? (
            <Button
              size="sm"
              variant="secondary"
              label={t("import.edit.addInstead", { kanji: meant })}
              onPress={() => void addKanji(meant)}
            />
          ) : null}
        </View>
      ) : null}

      {visible.length === 0 ? (
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {t("import.edit.nothingShown")}
        </Text>
      ) : (
        visible.map((draft) => (
          <EntryEditor
            key={draft.id}
            draft={draft}
            match={byKanji.get(draft.kanji)}
            language={language}
            second={showSecond ? second : null}
            languageName={languageName}
            lessons={lessons}
            onlyLesson={onlyLesson}
            suggestions={suggestions}
            purpose={purpose}
            onChange={(change) => update(draft.id, change)}
          />
        ))
      )}

      {pages > 1 ? (
        <View style={styles.pager}>
          <Button
            size="sm"
            variant="secondary"
            label="‹"
            disabled={current === 0}
            onPress={() => setPage(current - 1)}
          />
          <Text style={[styles.muted, { color: palette.textMuted }]}>
            {t("import.edit.page", { page: current + 1, pages })}
          </Text>
          <Button
            size="sm"
            variant="secondary"
            label="›"
            disabled={current >= pages - 1}
            onPress={() => setPage(current + 1)}
          />
        </View>
      ) : null}
    </View>
  );
}

/** The deck's lessons: named, ordered, added and removed. */
function LessonsPanel({
  value,
  onLessons,
  onChange,
  onRemoved,
}: {
  value: DeckDraft;
  onLessons: (lessons: DraftLesson[]) => void;
  onChange: (value: DeckDraft) => void;
  onRemoved: () => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { lessons, drafts } = value;

  const sizes = useMemo(() => {
    const out = new Map<string, { kanji: number; words: number }>();
    for (const draft of drafts) {
      if (draft.leftOut) continue;
      for (const word of draft.words) {
        const key = lessonOfWord(draft, word);
        if (!key) continue;
        const size = out.get(key) ?? { kanji: 0, words: 0 };
        size.words += 1;
        out.set(key, size);
      }
      if (draft.kanji && draft.lesson) {
        const size = out.get(draft.lesson) ?? { kanji: 0, words: 0 };
        size.kanji += 1;
        out.set(draft.lesson, size);
      }
    }
    return out;
  }, [drafts]);

  const rename = (key: string, name: string) =>
    onLessons(
      lessons.map((lesson) =>
        lesson.key === key ? { ...lesson, name } : lesson,
      ),
    );
  const move = (index: number, by: number) => {
    const next = [...lessons];
    const [lesson] = next.splice(index, 1);
    next.splice(index + by, 0, lesson);
    onLessons(next);
  };
  const remove = (key: string) => {
    // Its kanji and words are then in no lesson; nothing else is lost.
    onChange({
      ...value,
      lessons: lessons.filter((lesson) => lesson.key !== key),
      drafts: drafts.map((draft) => ({
        ...draft,
        lesson: draft.lesson === key ? null : draft.lesson,
        words: draft.words.map((word) =>
          word.lesson === key ? { ...word, lesson: null } : word,
        ),
      })),
    });
    onRemoved();
  };

  return (
    <View style={[styles.lessons, { borderColor: palette.border }]}>
      <Text style={[styles.label, { color: palette.textMuted }]}>
        {t("lessons.title", { count: lessons.length })}
      </Text>
      {lessons.length === 0 ? (
        <Text style={[styles.small, { color: palette.textMuted }]}>
          {t("lessons.none")}
        </Text>
      ) : (
        lessons.map((lesson, index) => {
          const size = sizes.get(lesson.key) ?? { kanji: 0, words: 0 };
          return (
            <View key={lesson.key} style={styles.lessonRow}>
              <Text style={[styles.value, { color: palette.textMuted }]}>
                {index + 1}.
              </Text>
              <View style={styles.lessonMain}>
                <TextInput
                  value={lesson.name}
                  onChangeText={(name) => rename(lesson.key, name)}
                  placeholder={t("lessons.namePlaceholder")}
                  placeholderTextColor={palette.textMuted}
                  accessibilityLabel={t("lessons.nameOf", { n: index + 1 })}
                  maxLength={128}
                  style={[
                    styles.input,
                    styles.lessonName,
                    {
                      color: palette.text,
                      backgroundColor: palette.surfaceAlt,
                      borderColor: lesson.name.trim()
                        ? palette.border
                        : palette.danger,
                    },
                  ]}
                />
                <Text style={[styles.small, { color: palette.textMuted }]}>
                  {t("lessons.size", { kanji: size.kanji, words: size.words })}
                </Text>
              </View>
              <View style={styles.lessonButtons}>
                <Button
                  size="sm"
                  variant="ghost"
                  label="↑"
                  disabled={index === 0}
                  onPress={() => move(index, -1)}
                />
                <Button
                  size="sm"
                  variant="ghost"
                  label="↓"
                  disabled={index === lessons.length - 1}
                  onPress={() => move(index, 1)}
                />
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={t("lessons.remove", {
                    name: lesson.name || String(index + 1),
                  })}
                  onPress={() => remove(lesson.key)}
                  style={styles.remove}
                >
                  <Text style={[styles.removeText, { color: palette.danger }]}>
                    ×
                  </Text>
                </Pressable>
              </View>
            </View>
          );
        })
      )}
      <View style={styles.addRow}>
        <Button
          size="sm"
          variant="ghost"
          label={t("lessons.add")}
          onPress={() =>
            onLessons([
              ...lessons,
              newLesson(t("lessons.defaultName", { n: lessons.length + 1 })),
            ])
          }
        />
      </View>
    </View>
  );
}

/**
 * Which lesson something is in: a chip with the lesson's name, which opens the
 * deck's lessons to pick from. `value` `undefined` shows "Choose…" (a bulk move).
 */
function LessonSelect({
  lessons,
  value,
  onChange,
  label,
}: {
  lessons: DraftLesson[];
  value: string | null | undefined;
  onChange: (lesson: string | null) => void;
  label: string;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const index = lessons.findIndex((lesson) => lesson.key === value);
  const name = (lesson: DraftLesson, at: number) =>
    lesson.name.trim() || String(at + 1);
  const shownName =
    value === undefined
      ? t("lessons.choose")
      : index >= 0
        ? name(lessons[index], index)
        : t("lessons.noLesson");

  return (
    <View style={styles.selectWrap}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityState={{ expanded: open }}
        onPress={() => setOpen(!open)}
        style={({ hovered }: any) => [
          styles.selectChip,
          {
            borderColor: hovered || open ? palette.primary : palette.border,
            backgroundColor: palette.surfaceAlt,
          },
        ]}
      >
        <Text
          style={[styles.chipText, { color: palette.text }]}
          numberOfLines={1}
        >
          {shownName} ▾
        </Text>
      </Pressable>
      {open ? (
        <View style={styles.options}>
          {[
            ...lessons.map((lesson, at) => ({
              key: lesson.key as string | null,
              label: name(lesson, at),
            })),
            { key: null, label: t("lessons.noLesson") },
          ].map((option) => {
            const active =
              value !== undefined && option.key === (value ?? null);
            return (
              <Pressable
                key={option.key ?? "*none"}
                accessibilityRole="radio"
                accessibilityState={{ checked: active }}
                onPress={() => {
                  setOpen(false);
                  onChange(option.key);
                }}
                style={({ hovered }: any) => [
                  styles.option,
                  {
                    borderColor:
                      active || hovered ? palette.primary : palette.border,
                    backgroundColor: active
                      ? palette.primarySoft
                      : palette.surface,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.chipText,
                    { color: active ? palette.primary : palette.text },
                  ]}
                >
                  {option.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}

/** One kanji (or the words without kanji): its fields, KanjiBase's beside them, its words. */
function EntryEditor({
  draft,
  match,
  language,
  second,
  languageName,
  lessons,
  onlyLesson,
  suggestions,
  purpose,
  onChange,
}: {
  draft: Draft;
  match: KanjiMatch | undefined;
  language: string;
  /** The second meaning language, when meanings are edited in two. */
  second: string | null;
  languageName: (code: string) => string;
  lessons: DraftLesson[];
  onlyLesson: string | null | undefined;
  suggestions: string[];
  purpose: "import" | "edit";
  onChange: (change: (draft: Draft) => Draft) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const kana = !draft.kanji;
  const editing = purpose === "edit";
  const set = (patch: Partial<Draft>) =>
    onChange((current) => ({ ...current, ...patch }));
  const kbIn = (code: string) =>
    match ? (match.library.meanings[code] ?? "") : "";
  const kbMeaning = match
    ? kbIn(language) || Object.values(match.library.meanings)[0] || ""
    : "";
  const kbMeaningLine =
    second && kbIn(second)
      ? `${kbMeaning}  ·  ${languageName(second)}: ${kbIn(second)}`
      : kbMeaning;
  const ownSecond = second ? (draft.meanings[second] ?? "") : "";

  return (
    <View
      style={[
        styles.entry,
        {
          borderColor: palette.border,
          backgroundColor: draft.leftOut ? palette.surfaceAlt : palette.surface,
        },
      ]}
    >
      <View style={styles.head}>
        <Text
          style={[
            kana ? styles.kanaTitle : styles.kanji,
            { color: palette.text },
          ]}
        >
          {kana ? t("import.edit.kanaSection") : draft.kanji}
        </Text>
        <View style={styles.badges}>
          {kana ? null : match ? (
            <>
              <Badge tone="primary" label={t("import.edit.inKanjiBase")} />
              {differs(match) ? (
                <Badge tone="warning" label={t("import.edit.differs")} />
              ) : null}
              {match.courses.slice(0, 2).map((course) => (
                <Tag key={course} label={course} />
              ))}
            </>
          ) : (
            <Badge tone="muted" label={t("import.edit.notInKanjiBase")} />
          )}
        </View>
        <Button
          size="sm"
          // Removing is a delete, styled as every delete is; putting it back is not.
          variant={draft.leftOut ? 'secondary' : 'danger'}
          label={
            draft.leftOut
              ? t(editing ? "deckEditor.keep" : "import.edit.include")
              : t(editing ? "deckEditor.remove" : "import.edit.leaveOut")
          }
          onPress={() => set({ leftOut: !draft.leftOut })}
        />
      </View>

      {draft.leftOut ? (
        <Text style={[styles.muted, { color: palette.textMuted }]}>
          {t(editing ? "deckEditor.removed" : "import.edit.leftOut")}
        </Text>
      ) : (
        <>
          {!kana && lessons.length ? (
            <View style={styles.fieldHead}>
              <Text style={[styles.label, { color: palette.textMuted }]}>
                {t("lessons.lesson")}
              </Text>
              <LessonSelect
                lessons={lessons}
                value={draft.lesson}
                onChange={(lesson) => set({ lesson })}
                label={t("lessons.lessonOf", { what: draft.kanji })}
              />
            </View>
          ) : null}

          {!kana ? (
            <>
              {/* -- readings -------------------------------------------- */}
              <Field
                label={t("import.edit.readings")}
                differs={Boolean(match?.readings_differ)}
                followKanjiBase={match ? draft.kbReadings : null}
                onFollow={(follow) => set({ kbReadings: follow })}
              >
                {match && draft.kbReadings ? (
                  <Following
                    value={readingsLine(
                      match.library.onyomi,
                      match.library.kunyomi,
                      t,
                    )}
                  />
                ) : (
                  <>
                    <View style={styles.pair}>
                      <View style={styles.half}>
                        <TextField
                          label={t("import.edit.onyomi")}
                          value={draft.onyomi}
                          onChangeText={(onyomi) => set({ onyomi })}
                          placeholder={t("import.edit.onyomiPlaceholder")}
                          style={styles.compact}
                        />
                      </View>
                      <View style={styles.half}>
                        <TextField
                          label={t("import.edit.kunyomi")}
                          value={draft.kunyomi}
                          onChangeText={(kunyomi) => set({ kunyomi })}
                          placeholder={t("import.edit.kunyomiPlaceholder")}
                          style={styles.compact}
                        />
                      </View>
                    </View>
                    {match ? (
                      <KanjiBaseHas
                        value={readingsLine(
                          match.library.onyomi,
                          match.library.kunyomi,
                          t,
                        )}
                        emptyHint={
                          !draft.onyomi.trim() && !draft.kunyomi.trim()
                        }
                        onCopy={() =>
                          set({
                            onyomi: joinReadings(match.library.onyomi),
                            kunyomi: joinReadings(match.library.kunyomi),
                          })
                        }
                      />
                    ) : null}
                  </>
                )}
              </Field>

              {/* -- meaning --------------------------------------------- */}
              <Field
                label={t("import.edit.meaning")}
                differs={Boolean(match?.meaning_differs)}
                followKanjiBase={match ? draft.kbMeaning : null}
                onFollow={(follow) => set({ kbMeaning: follow })}
              >
                {match && draft.kbMeaning ? (
                  <Following value={kbMeaningLine} />
                ) : (
                  <>
                    <View style={styles.pair}>
                      <View style={styles.half}>
                        <TextField
                          label={second ? languageName(language) : undefined}
                          value={draft.imi}
                          onChangeText={(imi) => set({ imi })}
                          placeholder={t("import.edit.meaningPlaceholder")}
                          accessibilityLabel={t("import.edit.meaningOf", {
                            kanji: draft.kanji,
                          })}
                          style={styles.compact}
                        />
                      </View>
                      {second ? (
                        <View style={styles.half}>
                          <TextField
                            label={languageName(second)}
                            value={ownSecond}
                            onChangeText={(text) =>
                              set({
                                meanings: { ...draft.meanings, [second]: text },
                              })
                            }
                            placeholder={t("import.edit.meaningPlaceholder")}
                            accessibilityLabel={t("import.edit.meaningOfIn", {
                              kanji: draft.kanji,
                              language: languageName(second),
                            })}
                            style={styles.compact}
                          />
                        </View>
                      ) : null}
                    </View>
                    {match ? (
                      <KanjiBaseHas
                        value={kbMeaningLine}
                        emptyHint={!draft.imi.trim()}
                        onCopy={() =>
                          set({
                            imi: kbMeaning,
                            ...(second && kbIn(second)
                              ? {
                                  meanings: {
                                    ...draft.meanings,
                                    [second]: kbIn(second),
                                  },
                                }
                              : {}),
                          })
                        }
                      />
                    ) : null}
                  </>
                )}
              </Field>
            </>
          ) : null}

          {/* -- words --------------------------------------------------- */}
          <Words
            draft={draft}
            match={match}
            language={language}
            second={second}
            languageName={languageName}
            lessons={lessons}
            onlyLesson={onlyLesson}
            suggestions={suggestions}
            onChange={onChange}
          />
        </>
      )}
    </View>
  );
}

/** A field group with, for a matched kanji, the Mine / KanjiBase switch. */
function Field({
  label,
  differs: different,
  followKanjiBase,
  onFollow,
  children,
}: {
  label: string;
  differs: boolean;
  /** `null`: KanjiBase does not have the kanji, so there is nothing to switch. */
  followKanjiBase: boolean | null;
  onFollow: (follow: boolean) => void;
  children: React.ReactNode;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.field}>
      <View style={styles.fieldHead}>
        <Text style={[styles.label, { color: palette.textMuted }]}>
          {label}
        </Text>
        {different ? (
          <Badge tone="warning" label={t("import.edit.fileDiffers")} />
        ) : null}
        {followKanjiBase !== null ? (
          <OptionRow<"mine" | "kanjibase">
            size="sm"
            selected={followKanjiBase ? "kanjibase" : "mine"}
            onSelect={(choice) => onFollow(choice === "kanjibase")}
            choices={[
              { value: "mine", label: t("import.edit.mine") },
              { value: "kanjibase", label: "KanjiBase" },
            ]}
          />
        ) : null}
      </View>
      {children}
    </View>
  );
}

/** KanjiBase's value, taken as it is: shown, not edited. */
function Following({ value }: { value: string }) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={[styles.following, { backgroundColor: palette.primarySoft }]}>
      <Text style={[styles.value, { color: palette.text }]}>
        {value || "—"}
      </Text>
      <Text style={[styles.small, { color: palette.textMuted }]}>
        {t("import.edit.followsKanjiBase")}
      </Text>
    </View>
  );
}

/** Under the learner's own fields: what KanjiBase has, and a way to start from it. */
function KanjiBaseHas({
  value,
  emptyHint,
  onCopy,
}: {
  value: string;
  /** The fields are empty: say what that means. */
  emptyHint: boolean;
  onCopy: () => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  return (
    <View style={styles.kbLine}>
      <Text style={[styles.small, styles.grow, { color: palette.textMuted }]}>
        KanjiBase: <Text style={{ color: palette.text }}>{value || "—"}</Text>
        {emptyHint ? `  ·  ${t("import.edit.emptyMeansKanjiBase")}` : ""}
      </Text>
      {value ? (
        <Pressable accessibilityRole="button" onPress={onCopy}>
          <Text style={[styles.link, { color: palette.primary }]}>
            {t("import.edit.copyIntoMine")}
          </Text>
        </Pressable>
      ) : null}
    </View>
  );
}

/** The kanji's words, editable, and KanjiBase's words the deck lacks, to tick in. */
function Words({
  draft,
  match,
  language,
  second,
  languageName,
  lessons,
  onlyLesson,
  suggestions,
  onChange,
}: {
  draft: Draft;
  match: KanjiMatch | undefined;
  language: string;
  second: string | null;
  languageName: (code: string) => string;
  lessons: DraftLesson[];
  /** Words without kanji: show only this lesson's (`null`: those in none; `undefined`: all). */
  onlyLesson: string | null | undefined;
  suggestions: string[];
  onChange: (change: (draft: Draft) => Draft) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [showAll, setShowAll] = useState(false);
  const kana = !draft.kanji;

  const setWord = (id: string, patch: Partial<DraftWord>) =>
    onChange((current) => ({
      ...current,
      words: current.words.map((word) =>
        word.id === id ? { ...word, ...patch } : word,
      ),
    }));
  const remove = (id: string) =>
    onChange((current) => ({
      ...current,
      words: current.words.filter((word) => word.id !== id),
    }));
  const add = () =>
    onChange((current) => ({
      ...current,
      words: [...current.words, newWord(kana ? (onlyLesson ?? null) : null)],
    }));
  const toggle = (id: string) =>
    onChange((current) => ({
      ...current,
      kbWords: current.kbWords.includes(id)
        ? current.kbWords.filter((item) => item !== id)
        : [...current.kbWords, id],
    }));

  const extra = match?.extra_words ?? [];
  const listed = showAll ? extra : extra.slice(0, WORDS_SHOWN);
  const allPicked =
    extra.length > 0 &&
    extra.every((word) => draft.kbWords.includes(word.kb_entity_id));
  // Words without kanji are filed one by one: with a lesson picked, only its words show.
  const rows = draft.words
    .map((word, index) => ({ word, index }))
    .filter(
      ({ word }) =>
        !kana || onlyLesson === undefined || word.lesson === onlyLesson,
    );
  const hidden = draft.words.length - rows.length;

  return (
    <View style={styles.field}>
      <Text style={[styles.label, { color: palette.textMuted }]}>
        {t("import.edit.words", { count: draft.words.length })}
      </Text>
      {rows.map(({ word, index }) => {
        const meaningful = hasMeaning(word);
        const half = Boolean(word.tango.trim()) !== meaningful;
        return (
          <View key={word.id} style={styles.word}>
            <View style={styles.wordRow}>
              <TextInput
                value={word.tango}
                onChangeText={(tango) => setWord(word.id, { tango })}
                placeholder={
                  draft.kanji
                    ? t("import.edit.wordPlaceholder")
                    : t("import.edit.kanaWordPlaceholder")
                }
                placeholderTextColor={palette.textMuted}
                accessibilityLabel={t("import.edit.wordN", { n: index + 1 })}
                style={[
                  styles.input,
                  styles.wordInput,
                  {
                    color: palette.text,
                    backgroundColor: palette.surfaceAlt,
                    borderColor:
                      half && !word.tango.trim()
                        ? palette.danger
                        : palette.border,
                  },
                ]}
              />
              <TextInput
                value={word.imi}
                onChangeText={(imi) => setWord(word.id, { imi })}
                placeholder={
                  second
                    ? t("import.edit.wordMeaningIn", {
                        language: languageName(language),
                      })
                    : t("import.edit.wordMeaningPlaceholder")
                }
                placeholderTextColor={palette.textMuted}
                accessibilityLabel={t("import.edit.wordMeaningN", {
                  n: index + 1,
                })}
                style={[
                  styles.input,
                  styles.meaningInput,
                  {
                    color: palette.text,
                    backgroundColor: palette.surfaceAlt,
                    borderColor:
                      half && !meaningful ? palette.danger : palette.border,
                  },
                ]}
              />
              {second ? (
                <TextInput
                  value={word.meanings[second] ?? ""}
                  onChangeText={(text) =>
                    setWord(word.id, {
                      meanings: { ...word.meanings, [second]: text },
                    })
                  }
                  placeholder={t("import.edit.wordMeaningIn", {
                    language: languageName(second),
                  })}
                  placeholderTextColor={palette.textMuted}
                  accessibilityLabel={t("import.edit.wordMeaningNIn", {
                    n: index + 1,
                    language: languageName(second),
                  })}
                  style={[
                    styles.input,
                    styles.meaningInput,
                    {
                      color: palette.text,
                      backgroundColor: palette.surfaceAlt,
                      borderColor:
                        half && !meaningful ? palette.danger : palette.border,
                    },
                  ]}
                />
              ) : null}
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={t("import.edit.removeWord", {
                  word: word.tango || String(index + 1),
                })}
                onPress={() => remove(word.id)}
                style={styles.remove}
              >
                <Text style={[styles.removeText, { color: palette.danger }]}>
                  ×
                </Text>
              </Pressable>
            </View>
            <View style={styles.wordExtras}>
              <View style={styles.grow}>
                <TagEditor
                  tags={word.labels}
                  onChange={(labels) => setWord(word.id, { labels })}
                  suggestions={suggestions}
                  of={word.tango || String(index + 1)}
                />
              </View>
              {kana && lessons.length ? (
                <LessonSelect
                  lessons={lessons}
                  value={word.lesson}
                  onChange={(lesson) => setWord(word.id, { lesson })}
                  label={t("lessons.lessonOf", {
                    what: word.tango || String(index + 1),
                  })}
                />
              ) : null}
            </View>
          </View>
        );
      })}
      {hidden > 0 ? (
        <Text style={[styles.small, { color: palette.textMuted }]}>
          {t("lessons.hiddenWords", { count: hidden })}
        </Text>
      ) : null}
      {draft.words.some(
        (word) => Boolean(word.tango.trim()) !== hasMeaning(word),
      ) ? (
        <Text style={[styles.small, { color: palette.danger }]}>
          {t("import.edit.incompleteWord")}
        </Text>
      ) : null}
      {!kana &&
      draft.kbWords.length === 0 &&
      !draft.words.some((word) => word.tango.trim() && hasMeaning(word)) ? (
        <Text style={[styles.small, { color: palette.warning }]}>
          {extra.length
            ? t("import.edit.noWordsYetKanjiBase")
            : t("import.edit.noWordsYet")}
        </Text>
      ) : null}
      <View style={styles.addRow}>
        <Button
          size="sm"
          variant="ghost"
          label={t("import.edit.addWord")}
          onPress={add}
        />
      </View>

      {extra.length ? (
        <View style={[styles.extra, { borderColor: palette.border }]}>
          <View style={styles.kbLine}>
            <Text
              style={[styles.label, styles.grow, { color: palette.textMuted }]}
            >
              {t("import.edit.kanjiBaseWords", { count: extra.length })}
            </Text>
            <Pressable
              accessibilityRole="button"
              onPress={() =>
                onChange((current) => ({
                  ...current,
                  kbWords: allPicked
                    ? []
                    : extra.map((word) => word.kb_entity_id),
                }))
              }
            >
              <Text style={[styles.link, { color: palette.primary }]}>
                {allPicked
                  ? t("import.edit.pickNone")
                  : t("import.edit.pickAll")}
              </Text>
            </Pressable>
          </View>
          {listed.map((word) => {
            const on = draft.kbWords.includes(word.kb_entity_id);
            return (
              <Pressable
                key={word.kb_entity_id}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: on }}
                accessibilityLabel={t("import.edit.addKanjiBaseWord", {
                  word: word.surface,
                })}
                onPress={() => toggle(word.kb_entity_id)}
                style={styles.extraRow}
              >
                <Checkbox state={on ? "checked" : "unchecked"} size={16} />
                <Text style={[styles.value, { color: palette.text }]}>
                  {word.surface}
                  {word.reading !== word.surface ? ` 【${word.reading}】` : ""}
                </Text>
                {word.labels?.length ? (
                  <Text style={[styles.small, { color: palette.primary }]}>
                    {word.labels.map((tag) => tagName(tag, t)).join(" · ")}
                  </Text>
                ) : null}
                <Text
                  style={[
                    styles.small,
                    styles.grow,
                    { color: palette.textMuted },
                  ]}
                  numberOfLines={1}
                >
                  {(word.meanings && word.meanings[language]) || word.imi}
                  {second && word.meanings?.[second]
                    ? `  ·  ${word.meanings[second]}`
                    : ""}
                </Text>
              </Pressable>
            );
          })}
          {extra.length > WORDS_SHOWN ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => setShowAll(!showAll)}
            >
              <Text style={[styles.link, { color: palette.primary }]}>
                {showAll
                  ? t("import.edit.showFewer")
                  : t("import.edit.showAll", { count: extra.length })}
              </Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

function readingsLine(
  onyomi: string[],
  kunyomi: string[],
  t: ReturnType<typeof useI18n>["t"],
): string {
  const parts = [
    onyomi.length ? `${t("import.edit.onShort")} ${onyomi.join(", ")}` : "",
    kunyomi.length ? `${t("import.edit.kunShort")} ${kunyomi.join(", ")}` : "",
  ].filter(Boolean);
  return parts.join("  ·  ");
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.lg },
  toolbar: { gap: spacing.md },
  search: { maxWidth: 360 },
  compact: { paddingVertical: spacing.sm, fontSize: 15 },
  bulk: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.sm,
  },
  muted: { fontSize: 14, lineHeight: 21 },
  small: { fontSize: 13, lineHeight: 19 },
  label: {
    fontSize: 12,
    fontWeight: "700",
    letterSpacing: 0.4,
    textTransform: "uppercase",
  },
  value: { fontSize: 15, lineHeight: 21 },
  link: { fontSize: 13, fontWeight: "700" },
  grow: { flex: 1 },
  entry: {
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.lg,
  },
  head: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: spacing.md,
  },
  kanji: { fontSize: 40, fontWeight: "600", lineHeight: 48 },
  kanaTitle: { fontSize: 18, fontWeight: "700" },
  badges: {
    flex: 1,
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.xs,
    minWidth: 160,
  },
  field: { gap: spacing.sm },
  fieldHead: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.md,
  },
  pair: { flexDirection: "row", flexWrap: "wrap", gap: spacing.md },
  half: { flexGrow: 1, flexBasis: 200 },
  following: {
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    gap: 2,
  },
  kbLine: {
    flexDirection: "row",
    alignItems: "baseline",
    flexWrap: "wrap",
    gap: spacing.md,
  },
  word: { gap: spacing.xs, paddingBottom: spacing.xs },
  wordExtras: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "flex-start",
    gap: spacing.sm,
  },
  sectionAddRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.sm,
  },
  kanjiInput: { width: 120, flexGrow: 0 },
  wordRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.sm,
  },
  input: {
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingVertical: 6,
    paddingHorizontal: spacing.md,
    fontSize: 15,
    // `outlineStyle` is a react-native-web extension; harmless on native.
    outlineStyle: "none",
  } as any,
  wordInput: { flexGrow: 1, flexBasis: 160 },
  meaningInput: { flexGrow: 2, flexBasis: 200 },
  remove: { paddingHorizontal: spacing.sm, paddingVertical: 4 },
  removeText: { fontSize: 22, lineHeight: 24, fontWeight: "600" },
  addRow: { flexDirection: "row" },
  extra: { borderTopWidth: 1, paddingTop: spacing.md, gap: spacing.sm },
  extraRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    flexWrap: "wrap",
  },
  pager: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: spacing.md,
  },
  lessons: {
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.md,
    gap: spacing.sm,
  },
  lessonRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  lessonMain: {
    flex: 1,
    minWidth: 0,
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    columnGap: spacing.sm,
    rowGap: 2,
  },
  lessonName: { flexGrow: 1, flexBasis: 140, minWidth: 0 },
  lessonButtons: { flexDirection: "row", alignItems: "center" },
  selectWrap: { gap: spacing.xs, maxWidth: "100%" },
  selectChip: {
    alignSelf: "flex-start",
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: 3,
    maxWidth: "100%",
  },
  chipText: { fontSize: 13, fontWeight: "600" },
  options: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  option: {
    borderWidth: 1,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: 3,
  },
});
