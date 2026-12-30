import React, { useState } from "react";
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import type { KanjiMatch } from "../api/decks";
import { useI18n } from "../i18n";
import {
  differs,
  hasMeaning,
  joinReadings,
  newWord,
  type Draft,
  type DraftLesson,
  type DraftWord,
} from "../lib/importDraft";
import { tagName } from "../lib/tags";
import { surfaceOfTango } from "../lib/words";
import { radius, spacing, useTheme } from "../theme";
import Button from "./Button";
import Checkbox from "./Checkbox";
import OptionRow from "./OptionRow";
import TagEditor from "./TagEditor";
import { Badge, Tag } from "./TaskCard";
import TextField from "./TextField";

/** KanjiBase words listed before "show all". */
const WORDS_SHOWN = 6;

/** One word: as written, its meanings, tags, its lesson when it has one of its own, and its link to KanjiBase. */
export function WordFields({
  word,
  index,
  kana,
  language,
  second,
  languageName,
  lessons,
  suggestions,
  onLinkWord,
  onChange,
  onRemove,
}: {
  word: DraftWord;
  /** Which one it is, to name one still empty. */
  index: number;
  /** Listed among the words without kanji. */
  kana: boolean;
  language: string;
  second: string | null;
  languageName: (code: string) => string;
  lessons: DraftLesson[];
  suggestions: string[];
  onLinkWord?: (word: DraftWord) => void;
  onChange: (patch: Partial<DraftWord>) => void;
  onRemove: () => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const meaningful = hasMeaning(word);
  const half = Boolean(word.tango.trim()) !== meaningful;
  return (
    <View style={styles.word}>
      <View style={styles.wordRow}>
        <TextInput
          value={word.tango}
          onChangeText={(tango) => onChange({ tango })}
          placeholder={
            !kana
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
          onChangeText={(imi) => onChange({ imi })}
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
              onChange({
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
          onPress={onRemove}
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
            onChange={(labels) => onChange({ labels })}
            suggestions={suggestions}
            of={word.tango || String(index + 1)}
          />
        </View>
        {onLinkWord && word.serverId && !word.kbId ? (
          <Button
            size="sm"
            variant="secondary"
            label={t("linkWord.linkToKanjiBase")}
            accessibilityLabel={t("linkWord.title", { word: surfaceOfTango(word.tango) })}
            onPress={() => onLinkWord(word)}
          />
        ) : null}
        {kana && lessons.length ? (
          <LessonSelect
            lessons={lessons}
            value={word.lesson}
            onChange={(lesson) => onChange({ lesson })}
            label={t("lessons.lessonOf", {
              what: word.tango || String(index + 1),
            })}
          />
        ) : null}
      </View>
    </View>
  );
}

/**
 * Which lesson something is in: a chip with the lesson's name, which opens the
 * deck's lessons to pick from. `value` `undefined` shows "Choose…" (a bulk move).
 */
export function LessonSelect({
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

/** One kanji: its fields, KanjiBase's beside them, its words. */
export function KanjiFields({
  draft,
  match,
  language,
  second,
  languageName,
  lessons,
  suggestions,
  purpose,
  onLinkWord,
  onChange,
}: {
  draft: Draft;
  match: KanjiMatch | undefined;
  language: string;
  /** The second meaning language, when meanings are edited in two. */
  second: string | null;
  languageName: (code: string) => string;
  lessons: DraftLesson[];
  suggestions: string[];
  purpose: "import" | "edit";
  onLinkWord?: (word: DraftWord) => void;
  onChange: (change: (draft: Draft) => Draft) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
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
      style={styles.entry}
    >
      <View style={styles.head}>
        <Text
          style={[
            styles.kanji,
            { color: palette.text },
          ]}
        >
          {draft.kanji}
        </Text>
        <View style={styles.badges}>
          {match ? (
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
          {lessons.length ? (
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

          {/* -- words --------------------------------------------------- */}
          <Words
            draft={draft}
            match={match}
            language={language}
            second={second}
            languageName={languageName}
            lessons={lessons}
            suggestions={suggestions}
            onLinkWord={onLinkWord}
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
  suggestions,
  onLinkWord,
  onChange,
}: {
  draft: Draft;
  match: KanjiMatch | undefined;
  language: string;
  second: string | null;
  languageName: (code: string) => string;
  lessons: DraftLesson[];
  suggestions: string[];
  onLinkWord?: (word: DraftWord) => void;
  onChange: (change: (draft: Draft) => Draft) => void;
}) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [showAll, setShowAll] = useState(false);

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
      words: [...current.words, newWord()],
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
  return (
    <View style={styles.field}>
      <Text style={[styles.label, { color: palette.textMuted }]}>
        {t("import.edit.words", { count: draft.words.length })}
      </Text>
      {draft.words.map((word, index) => (
        <WordFields
          key={word.id}
          word={word}
          index={index}
          kana={false}
          language={language}
          second={second}
          languageName={languageName}
          lessons={lessons}
          suggestions={suggestions}
          onLinkWord={onLinkWord}
          onChange={(patch) => setWord(word.id, patch)}
          onRemove={() => remove(word.id)}
        />
      ))}
      {draft.words.some(
        (word) => Boolean(word.tango.trim()) !== hasMeaning(word),
      ) ? (
        <Text style={[styles.small, { color: palette.danger }]}>
          {t("import.edit.incompleteWord")}
        </Text>
      ) : null}
      {draft.kbWords.length === 0 &&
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
  compact: { paddingVertical: spacing.sm, fontSize: 15 },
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
  entry: { gap: spacing.lg },
  head: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: spacing.md,
  },
  kanji: { fontSize: 40, fontWeight: "600", lineHeight: 48 },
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
    // No focus ring on the web; web only, since native React Native rejects `none`.
    ...Platform.select({ web: { outlineStyle: "none" } as object }),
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
