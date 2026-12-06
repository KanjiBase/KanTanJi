import React from 'react';

import { useI18n } from '../i18n';
import type { DraftLesson } from '../lib/importDraft';
import Button from './Button';
import Dialog from './Dialog';
import LessonListEditor from './LessonListEditor';

type Props = {
  visible: boolean;
  lessons: DraftLesson[];
  /** How many of the deck's kanji and words each lesson holds. */
  sizes: ReadonlyMap<string, { kanji: number; words: number }>;
  onChange: (lessons: DraftLesson[]) => void;
  onRemove: (key: string) => void;
  onClose: () => void;
};

/**
 * The lessons of a deck being built: named, ordered, added and removed here,
 * filled from the menu on each kanji tile. Changes apply as they are made and
 * are saved with the deck.
 */
export default function BuilderLessonsDialog({ visible, lessons, sizes, onChange, onRemove, onClose }: Props) {
  const { t } = useI18n();
  return (
    <Dialog
      visible={visible}
      title={t('decks.lessonsTitle')}
      subtitle={t('decks.lessonsHint')}
      onClose={onClose}
      footer={<Button label={t('decks.lessonsDone')} onPress={onClose} />}
    >
      <LessonListEditor lessons={lessons} sizes={sizes} onChange={onChange} onRemove={onRemove} />
    </Dialog>
  );
}
