import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { StepInput } from '../../api/teaching';
import { useI18n, type TranslationKey } from '../../i18n';
import { earlier, stepDraft, stepInput, stepProblem } from '../../lib/curriculum';
import { badWhen } from '../../lib/when';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import type { StepDraft, StepKind } from '../../steps/base';
import { EDITORS, type EditorProps } from '../../steps/editors';
import { radius, spacing, useTheme } from '../../theme';
import type { ClassUnit, Lesson, Step } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import TextField from '../TextField';
import WaitsField from './WaitsField';

type Props = Pick<EditorProps, 'decks' | 'unit' | 'work' | 'files' | 'onUpload' | 'onWrite'> & {
  kind: StepKind;
  /** Null for a new one, which starts from `start`. */
  step: Step | null;
  start?: Partial<StepDraft>;
  units: ClassUnit[];
  lessons: Record<string, Lesson[]>;
  busy: boolean;
  onSave: (input: StepInput) => void;
  onCancel: () => void;
};

const BLANK: StepDraft = { title: '', settings: {}, deck_id: null, assignment_id: null, test_id: null, file_id: null };

/** Writing or changing one step, in place: what its kind asks for, then when it opens. */
export default function StepEditor({
  kind, step, start, unit, units, lessons, decks, work, files, busy, onUpload, onWrite, onSave, onCancel,
}: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const [opened] = useState(() => (step ? stepDraft(step) : { ...BLANK, ...start, opens_at: '', after: [] }));
  const [draft, setDraft] = useState(opened);
  const [problem, setProblem] = useState<TranslationKey | null>(null);
  //-- When it opens is asked for only by those who want it otherwise than with the unit.
  const [timing, setTiming] = useState(Boolean(opened.opens_at || opened.after.length));
  useUnsavedChanges(JSON.stringify(draft) !== JSON.stringify(opened) && !busy);
  const change = (fields: Partial<typeof draft>) => {
    setProblem(null);
    setDraft((current) => ({ ...current, ...fields }));
  };
  const Editor = EDITORS[kind.key];
  const save = () => {
    const found = stepProblem(kind, draft);
    setProblem(found);
    if (!found) onSave(stepInput(kind, draft));
  };

  return (
    <View style={[styles.box, { borderColor: palette.border, backgroundColor: palette.surface }]}>
      {step ? null : <Text style={[styles.heading, { color: palette.text }]}>{t(kind.labelKey)}</Text>}
      <Editor draft={draft} onChange={change} decks={decks} unit={unit} work={work} files={files} onUpload={onUpload} onWrite={onWrite} disabled={busy} />
      {timing ? (
        <>
          <WaitsField
            before={earlier(units, unit.id, step?.id ?? null)}
            ownUnit={unit.id}
            lessons={lessons}
            value={draft.after}
            onChange={(after) => change({ after })}
            disabled={busy}
          />
          <View style={styles.narrow}>
            <TextField
              label={t('unlock.notBefore', { optional: t('common.optional') })}
              value={draft.opens_at}
              onChangeText={(opens_at) => change({ opens_at })}
              placeholder={t('tests.availableFromPlaceholder')}
              autoCorrect={false}
              editable={!busy}
              errorText={badWhen(draft.opens_at) ? t('tests.badTime') : null}
            />
          </View>
        </>
      ) : (
        <View style={styles.row}>
          <Button size="sm" variant="ghost" label={t('unlock.add')} disabled={busy} onPress={() => setTiming(true)} />
        </View>
      )}
      {problem ? <Banner tone="error">{t(problem)}</Banner> : null}
      <View style={styles.row}>
        <Button size="sm" label={step ? t('common.save') : t('plan.addStep')} loading={busy} onPress={save} />
        <Button size="sm" variant="secondary" label={t('common.cancel')} disabled={busy} onPress={onCancel} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.md },
  heading: { fontSize: 15, fontWeight: '700' },
  narrow: { width: '100%', maxWidth: 420 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
