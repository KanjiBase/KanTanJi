import React from 'react';
import { Linking, StyleSheet, Text, View } from 'react-native';

import Button from '../components/Button';
import { useI18n } from '../i18n';
import { isDone } from '../lib/curriculum';
import { spacing, useTheme } from '../theme';
import type { Step } from '../types';
import { getKind } from './registry';

/** What is done with a step that is only looked at (`hooks/useMaterials.ts`). */
export type MaterialDesk = {
  read: (step: Step) => void;
  openFile: (step: Step) => void;
  mark: (step: Step, done: boolean) => void;
};

type MaterialProps = { step: Step; desk: MaterialDesk };

export function useName(step: Step): string {
  const { t, meaningLanguage: language } = useI18n();
  return getKind(step.kind)?.name(step, { t, language }) ?? step.title;
}

/** For what the student says themselves they are done with. */
function MarkButton({ step, desk }: MaterialProps) {
  const { t } = useI18n();
  const name = useName(step);
  if (step.total == null) return null;
  const done = isDone(step);
  const label = t(done ? 'steps.unmark' : 'steps.markDone');
  return (
    <View style={styles.row}>
      <Button
        size="sm"
        variant={done ? 'ghost' : 'secondary'}
        label={label}
        accessibilityLabel={`${label}: ${name}`}
        onPress={() => desk.mark(step, !done)}
      />
    </View>
  );
}

function ReadAction({ step, desk }: MaterialProps) {
  const { t } = useI18n();
  const name = useName(step);
  return (
    <Button size="sm" label={t('steps.read')} accessibilityLabel={`${t('steps.read')}: ${name}`} onPress={() => desk.read(step)} />
  );
}

function OpenFileAction({ step, desk }: MaterialProps) {
  const { t } = useI18n();
  const name = useName(step);
  return (
    <Button size="sm" label={t('steps.open')} accessibilityLabel={`${t('steps.open')}: ${name}`} onPress={() => desk.openFile(step)} />
  );
}

function FileBody(props: MaterialProps) {
  const { palette } = useTheme();
  const { text } = props.step.settings;
  return (
    <>
      {text ? <Text style={[styles.text, { color: palette.text }]}>{text}</Text> : null}
      <MarkButton {...props} />
    </>
  );
}

function NoteText({ step }: Pick<MaterialProps, 'step'>) {
  const { palette } = useTheme();
  const name = useName(step);
  const { text, url } = step.settings;
  return (
    <>
      {text && text !== name ? <Text style={[styles.text, { color: palette.text }]}>{text}</Text> : null}
      {url ? (
        <Text
          accessibilityRole="link"
          onPress={() => void Linking.openURL(url)}
          style={[styles.text, styles.link, { color: palette.primary }]}
        >
          {url}
        </Text>
      ) : null}
    </>
  );
}

function NoteBody(props: MaterialProps) {
  return (
    <>
      <NoteText {...props} />
      <MarkButton {...props} />
    </>
  );
}

type MaterialView = { Action?: React.ComponentType<MaterialProps>; Body?: React.ComponentType<MaterialProps> };

/** The kinds that are looked at rather than answered, in the plan and in homework. */
export const MATERIALS: Record<string, MaterialView> = {
  reading: { Action: ReadAction, Body: MarkButton },
  file: { Action: OpenFileAction, Body: FileBody },
  note: { Body: NoteBody },
};

/**
 * One of them beside the questions of a paper. A text comes without the
 * Reader's furigana and meanings, which could be what is asked.
 */
export function Sheet({ step, openFile }: { step: Step; openFile: MaterialDesk['openFile'] }) {
  const { palette } = useTheme();
  const name = useName(step);
  const { text } = step.settings;
  return (
    <View style={styles.sheet}>
      {step.title || step.kind === 'note' ? <Text style={[styles.name, { color: palette.text }]}>{name}</Text> : null}
      {step.file ? <OpenFileAction step={step} desk={{ openFile } as MaterialDesk} /> : null}
      {step.kind === 'note' ? <NoteText step={step} /> : text ? <Text style={[styles.reading, { color: palette.text }]}>{text}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row' },
  text: { fontSize: 15, lineHeight: 22 },
  link: { textDecorationLine: 'underline' },
  sheet: { gap: spacing.sm, alignItems: 'flex-start' },
  name: { fontSize: 16, fontWeight: '700' },
  reading: { fontSize: 18, lineHeight: 32 },
});
