import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { listDecks } from '../../api/decks';
import * as teaching from '../../api/teaching';
import type { PlannedUnit } from '../../api/teaching';
import { useI18n } from '../../i18n';
import { teachable } from '../../lib/focus';
import { useUnsavedChanges } from '../../navigation/NavigationContext';
import { radius, spacing, useTheme } from '../../theme';
import type { Classroom, DeckMeta } from '../../types';
import Banner from '../Banner';
import Button from '../Button';
import ClassLanguage from '../ClassLanguage';
import OptionRow from '../OptionRow';
import SearchSelect from '../SearchSelect';
import TextField from '../TextField';
import OrderingFields, { useOrdering, type RangeDraft } from './OrderingFields';
import PlanFields, { NEW_PLAN, planOf } from './PlanFields';

type From = 'ordering' | 'copy' | 'empty';

type Props = {
  /** The classes the teacher has, to copy one. */
  own: Classroom[];
  onCreated: (room: Classroom) => Promise<void>;
  onCopy: (room: Classroom) => void;
  onCancel: () => void;
};

/** A new class: a name, whose order of kanji it follows and how fast, and the plan that comes to. */
export default function CreateClass({ own, onCreated, onCopy, onCancel }: Props) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const [decks, setDecks] = useState<DeckMeta[]>([]);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  //-- The teacher's own language until another is picked.
  const [language, setLanguage] = useState<string | null>(null);
  const [from, setFrom] = useState<From>('ordering');
  const [range, setRange] = useState<RangeDraft>({ deck_id: null, first: '', last: '' });
  const [draft, setDraft] = useState(NEW_PLAN);
  const [units, setUnits] = useState<PlannedUnit[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useUnsavedChanges(Boolean(name.trim() || range.deck_id) && !busy);
  const ordering = useOrdering(range);
  const plan = from === 'ordering' ? planOf(draft, ordering) : null;

  useEffect(() => {
    const controller = new AbortController();
    listDecks(controller.signal)
      .then((list) => setDecks(teachable(list)))
      .catch((err) => {
        if (!controller.signal.aborted) setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      });
    return () => controller.abort();
  }, [t]);

  const create = async () => {
    setError(null);
    setBusy(true);
    try {
      await onCreated(
        await teaching.createClassroom({
          name: name.trim(),
          description: description.trim(),
          meaning_language: language ?? meaningLanguage,
          ordering: from === 'ordering' ? ordering.input : null,
          plan,
        }),
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.unknownError'));
      setBusy(false);
    }
  };
  const ready = name.trim() && (from === 'empty' || (plan && units?.length));

  return (
    <View style={[styles.box, { borderColor: palette.border, backgroundColor: palette.surface }]}>
      <Text accessibilityRole="header" style={[styles.title, { color: palette.text }]}>{t('classes.create')}</Text>
      <View style={styles.row}>
        <View style={styles.half}>
          <TextField
            label={t('classes.className')}
            value={name}
            onChangeText={setName}
            placeholder={t('classes.classNamePlaceholder')}
            maxLength={96}
            editable={!busy}
          />
        </View>
        <View style={styles.half}>
          <TextField
            label={t('classes.description', { optional: t('common.optional') })}
            value={description}
            onChangeText={setDescription}
            editable={!busy}
          />
        </View>
      </View>
      <OptionRow<From>
        selected={from}
        onSelect={setFrom}
        choices={[
          { value: 'ordering', label: t('create.fromOrdering') },
          ...(own.length > 0 ? [{ value: 'copy' as const, label: t('create.fromCopy') }] : []),
          { value: 'empty', label: t('create.empty') },
        ]}
      />
      {from === 'copy' ? (
        <View style={styles.half}>
          <SearchSelect
            label={t('create.copyWhich')}
            multiple={false}
            options={own.map((room) => ({ value: room.id, label: room.name }))}
            selected={[]}
            onChange={([id]) => {
              const room = own.find((one) => one.id === id);
              if (room) onCopy(room);
            }}
            placeholder={t('create.copyPlaceholder')}
            searchPlaceholder={t('focus.search')}
            noMatches={t('select.noMatches')}
          />
        </View>
      ) : (
        <>
          <ClassLanguage selected={language ?? meaningLanguage} onSelect={setLanguage} />
          {from === 'ordering' ? (
            <>
              <OrderingFields decks={decks} draft={range} onChange={setRange} range={ordering} disabled={busy} />
              {range.deck_id ? (
                <PlanFields draft={draft} onChange={setDraft} range={ordering} plan={plan} onPreview={setUnits} disabled={busy} />
              ) : null}
            </>
          ) : (
            <Text style={[styles.hint, { color: palette.textMuted }]}>{t('create.emptyHint')}</Text>
          )}
        </>
      )}
      {error ? <Banner tone="error">{error}</Banner> : null}
      <View style={styles.row}>
        {from === 'copy' ? null : (
          <Button label={t('classes.create')} loading={busy} disabled={!ready} onPress={() => void create()} />
        )}
        <Button label={t('common.cancel')} variant="secondary" disabled={busy} onPress={onCancel} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderWidth: 1, borderRadius: radius.md, padding: spacing.lg, gap: spacing.lg },
  title: { fontSize: 18, fontWeight: '700' },
  hint: { fontSize: 14, lineHeight: 20 },
  half: { flexGrow: 1, flexBasis: 260, maxWidth: 420 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md },
});
