import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { useFavourites } from '../context/FavouritesContext';
import { useDeal } from '../hooks/useDeal';
import { useScript } from '../context/ScriptContext';
import { useI18n } from '../i18n';
import { itemNames, nameShown, type ItemName } from '../lib/itemNames';
import { DEFAULT_SIZE } from '../lib/today';
import { spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Dialog from './Dialog';
import StarButton from './StarButton';
import TextField from './TextField';

/** Every favourite, to look one up or take its star off. */
export default function FavouritesDialog({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { writeWord } = useScript();
  const { starred } = useFavourites();
  const read = useDeal();
  const [names, setNames] = useState<Map<string, ItemName> | null>(null);
  const [query, setQuery] = useState('');
  //-- The list as it was opened: one whose star was taken off stays, to put it back.
  const [listed, setListed] = useState<string[]>([]);

  useEffect(() => {
    if (!visible) return;
    setQuery('');
    setListed(starred ?? []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible]);
  useEffect(() => {
    if (!visible || !read) return;
    let cancelled = false;
    void read(DEFAULT_SIZE).then(({ decks }) => {
      if (!cancelled) setNames(itemNames(decks, meaningLanguage));
    });
    return () => {
      cancelled = true;
    };
  }, [visible, read, meaningLanguage]);

  const needle = query.trim().toLocaleLowerCase();
  const shown = useMemo(
    () =>
      listed.flatMap((item) => {
        const name = names?.get(item);
        const matches = name && [name.text, name.reading, name.meaning].some((part) => part.toLocaleLowerCase().includes(needle));
        return matches ? [{ item, ...name }] : [];
      }),
    [listed, names, needle],
  );
  const elsewhere = names ? listed.filter((item) => !names.has(item)).length : 0;

  return (
    <Dialog
      visible={visible}
      title={t('favourites.title')}
      subtitle={t('favourites.hint')}
      onClose={onClose}
      footer={<Button label={t('common.close')} onPress={onClose} />}
    >
      {names === null ? (
        <ActivityIndicator color={palette.primary} />
      ) : (
        <>
          {listed.length > 8 ? (
            <TextField
              value={query}
              onChangeText={setQuery}
              placeholder={t('favourites.search')}
              accessibilityLabel={t('favourites.search')}
              autoCorrect={false}
            />
          ) : null}
          {shown.map(({ item, text: asWritten, reading, meaning }) => {
            const text = nameShown(item, { text: asWritten, reading, meaning }, writeWord);
            return (
            <View key={item} style={[styles.row, { borderColor: palette.border }]}>
              <View style={styles.text}>
                <Text style={[styles.word, { color: palette.text }]}>
                  {text}
                  {reading && reading !== text ? <Text style={[styles.reading, { color: palette.textMuted }]}> 【{reading}】</Text> : null}
                </Text>
                <Text style={{ color: palette.textMuted }} numberOfLines={2}>{meaning}</Text>
              </View>
              <StarButton item={item} name={text} />
            </View>
            );
          })}
          {needle && shown.length === 0 ? <Banner>{t('favourites.noMatch')}</Banner> : null}
          {elsewhere > 0 ? <Banner>{t('favourites.elsewhere', { count: elsewhere })}</Banner> : null}
        </>
      )}
    </Dialog>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, borderTopWidth: 1, paddingTop: spacing.md },
  text: { flex: 1, gap: 2 },
  word: { fontSize: 18, fontWeight: '600' },
  reading: { fontSize: 14, fontWeight: '400' },
});
