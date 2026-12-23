import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import * as teaching from '../../api/teaching';
import { useI18n, type TranslationKey } from '../../i18n';
import {
  BLOCKING,
  copyToSave,
  dateIssues,
  datesOf,
  type CopyDates,
  type CopyPlan,
  type DateIssue,
} from '../../lib/copyClass';
import { dayWhen, deviceTimeZone, inputWhen, isDay, parseWhen } from '../../lib/when';
import { getKind } from '../../steps/registry';
import { spacing, useTheme } from '../../theme';
import type { Classroom } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import ClassLanguage from '../ClassLanguage';
import Dialog from '../Dialog';
import OptionRow from '../OptionRow';
import TextField from '../TextField';

type Props = {
  room: Classroom;
  onClose: () => void;
  onCopied: (copy: Classroom) => void;
};

const MODES: { value: teaching.CopyMode; label: TranslationKey; hint: TranslationKey }[] = [
  { value: 'weekdays', label: 'copy.weekdays', hint: 'copy.weekdaysHint' },
  { value: 'exact', label: 'copy.exact', hint: 'copy.exactHint' },
  { value: 'fit', label: 'copy.fit', hint: 'copy.fitHint' },
  { value: 'undated', label: 'copy.undated', hint: 'copy.undatedHint' },
];
const ISSUES: Record<DateIssue, TranslationKey> = {
  bad: 'tests.badTime',
  order: 'copy.issueOrder',
  deadline: 'copy.issueDeadline',
  past: 'copy.issuePast',
  sameDay: 'copy.issueSameDay',
};

/**
 * A class once more for new students. First how its dates should move, then
 * every date as it would be, to change by hand; nothing is made before that.
 */
export default function CopyClassDialog({ room, onClose, onCopied }: Props) {
  const { palette } = useTheme();
  const { t, language: interfaceLanguage } = useI18n();
  const [name, setName] = useState(t('copy.nameOf', { name: room.name }).slice(0, 96));
  const [language, setLanguage] = useState<string | null>(room.meaning_language ?? null);
  const [mode, setMode] = useState<teaching.CopyMode>('weekdays');
  const [start, setStart] = useState(() => inputWhen(new Date().toISOString()).slice(0, 10));
  const [end, setEnd] = useState('');
  const [archiveOld, setArchiveOld] = useState(false);
  const [plan, setPlan] = useState<CopyPlan | null>(null);
  const [dates, setDates] = useState<CopyDates>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const undated = mode === 'undated';
  const ready = Boolean(name.trim()) && (undated || (isDay(start) && (mode !== 'fit' || isDay(end))));
  const issues = plan ? dateIssues(plan, dates, { looseWait: undated, now: Date.now() }) : {};
  const blocked = Object.values(issues).some((issue) => BLOCKING.has(issue));
  const flagged = Object.keys(issues).length;

  const run = async (action: () => Promise<void>) => {
    setError(null);
    setBusy(true);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
    } finally {
      setBusy(false);
    }
  };
  const preview = () =>
    run(async () => {
      const next = await teaching.previewCopy(room.id, {
        mode,
        start: undated ? null : start.trim(),
        end: mode === 'fit' ? end.trim() : null,
        time_zone: deviceTimeZone(),
      });
      setPlan(next);
      setDates(datesOf(next));
    });
  const create = () =>
    run(async () => {
      const copy = await teaching.copyClass(room.id, {
        name: name.trim(),
        description: room.description,
        meaning_language: language,
        ...copyToSave(plan!, dates),
        loose_unit_title: undated ? t('copy.looseUnit') : null,
        archive_old: archiveOld,
      });
      onCopied(copy);
    });

  const patch = (id: string, fields: Partial<CopyDates[string]>) =>
    setDates((current) => ({ ...current, [id]: { ...current[id], ...fields } }));

  /** One date: what it was, and the new one to change. */
  const dateField = (id: string, title: string, label: string, field: 'from' | 'due', old: string | null, empty: string) => {
    const typed = dates[id][field];
    const when = parseWhen(typed);
    return (
      <View style={styles.date}>
        <TextField
          label={label}
          accessibilityLabel={`${label}: ${title}`}
          value={typed}
          onChangeText={(value) => patch(id, { [field]: value })}
          placeholder={empty}
          autoCorrect={false}
          editable={!busy}
        />
        <Text style={[styles.hint, { color: palette.textMuted }]}>
          {[
            old ? t('copy.was', { when: dayWhen(old, interfaceLanguage) }) : null,
            when ? t('copy.becomes', { when: dayWhen(when, interfaceLanguage) }) : null,
          ]
            .filter(Boolean)
            .join(' · ')}
        </Text>
      </View>
    );
  };
  const issueOf = (id: string) => {
    const issue = issues[id];
    return issue ? (
      <Text style={[styles.hint, { color: BLOCKING.has(issue) ? palette.danger : palette.warning }]}>
        {t(ISSUES[issue])}
      </Text>
    ) : null;
  };
  const workRows = (unitId: string | null) =>
    plan!.work
      .filter((item) => item.unit_id === unitId)
      .map((item) => (
        <View key={item.id} style={[styles.work, { borderColor: palette.border }]}>
          <Text style={[styles.name, { color: palette.text }]}>
            {item.kind === 'step' ? item.title : `${t(getKind(item.kind)!.labelKey)}: ${item.title}`}
          </Text>
          {item.kind !== 'homework' && (item.old_available_from || dates[item.id].from)
            ? dateField(item.id, item.title, t('curriculum.opensAt'), 'from', item.old_available_from, t('curriculum.openingNow'))
            : null}
          {item.kind === 'step'
            ? null
            : dateField(item.id, item.title, t('copy.deadline'), 'due', item.old_due_at, t('copy.noDeadline'))}
          {issueOf(item.id)}
        </View>
      ));

  return (
    <Dialog
      visible
      title={t('copy.title', { name: room.name })}
      subtitle={plan ? t('copy.previewHint') : t('copy.hint')}
      onClose={busy ? () => undefined : onClose}
      footer={
        plan ? (
          <>
            <Button label={t('common.back')} variant="secondary" disabled={busy} onPress={() => setPlan(null)} />
            <Button label={t('copy.create')} loading={busy} disabled={blocked} onPress={create} />
          </>
        ) : (
          <>
            <Button label={t('common.cancel')} variant="secondary" disabled={busy} onPress={onClose} />
            <Button label={t('copy.preview')} loading={busy} disabled={!ready} onPress={preview} />
          </>
        )
      }
    >
      {error ? <Banner tone="error">{error}</Banner> : null}
      {plan ? (
        <>
          {flagged > 0 ? <Banner tone={blocked ? 'error' : 'info'}>{t('copy.flagged', { count: flagged })}</Banner> : null}
          {plan.units.length + plan.work.length === 0 ? <Banner>{t('copy.nothing')}</Banner> : null}
          {plan.units.map((unit) => (
            <View key={unit.id} style={styles.unit}>
              <Text style={[styles.title, { color: palette.text }]}>{unit.title}</Text>
              {dateField(
                unit.id,
                unit.title,
                t('curriculum.opensAt'),
                'from',
                unit.old_opens_at,
                unit.opening === 'now' ? t('curriculum.openingNow') : t('curriculum.openingLater'),
              )}
              {issueOf(unit.id)}
              {workRows(unit.id)}
            </View>
          ))}
          {plan.work.some((item) => item.unit_id === null) ? (
            <View style={styles.unit}>
              <Text style={[styles.title, { color: palette.text }]}>
                {undated ? t('copy.looseUnit') : t('copy.loose')}
              </Text>
              {workRows(null)}
            </View>
          ) : null}
        </>
      ) : (
        <>
          <TextField
            label={t('copy.name')}
            value={name}
            onChangeText={setName}
            maxLength={96}
            editable={!busy}
          />
          <ClassLanguage selected={language} onSelect={setLanguage} />
          <View style={styles.field}>
            <Text style={[styles.label, { color: palette.textMuted }]}>{t('copy.mode')}</Text>
            <OptionRow<teaching.CopyMode>
              selected={mode}
              onSelect={setMode}
              choices={MODES.map((item) => ({ value: item.value, label: t(item.label) }))}
            />
            <Text style={[styles.hint, { color: palette.textMuted }]}>
              {t(MODES.find((item) => item.value === mode)!.hint)}
            </Text>
          </View>
          {!undated ? (
            <TextField
              label={t('copy.start')}
              value={start}
              onChangeText={setStart}
              placeholder="YYYY-MM-DD"
              autoCorrect={false}
              editable={!busy}
              errorText={start.trim() && !isDay(start) ? t('copy.badDay') : null}
            />
          ) : null}
          {mode === 'fit' ? (
            <TextField
              label={t('copy.end')}
              value={end}
              onChangeText={setEnd}
              placeholder="YYYY-MM-DD"
              autoCorrect={false}
              editable={!busy}
              errorText={end.trim() && !isDay(end) ? t('copy.badDay') : null}
            />
          ) : null}
          <View style={styles.field}>
            <Text style={[styles.label, { color: palette.textMuted }]}>{t('copy.oldClass')}</Text>
            <OptionRow<'keep' | 'archive'>
              selected={archiveOld ? 'archive' : 'keep'}
              onSelect={(value) => setArchiveOld(value === 'archive')}
              choices={[
                { value: 'keep', label: t('copy.keepOld') },
                { value: 'archive', label: t('copy.archiveOld') },
              ]}
            />
          </View>
        </>
      )}
    </Dialog>
  );
}

const styles = StyleSheet.create({
  field: { gap: spacing.sm },
  label: { fontSize: 13, fontWeight: '600', letterSpacing: 0.3, textTransform: 'uppercase' },
  hint: { fontSize: 14, lineHeight: 20 },
  unit: { gap: spacing.sm },
  title: { fontSize: 17, fontWeight: '700' },
  name: { fontSize: 15, fontWeight: '600' },
  work: { gap: spacing.sm, borderLeftWidth: 2, paddingLeft: spacing.md },
  date: { gap: spacing.xs },
});
