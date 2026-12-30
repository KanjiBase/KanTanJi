import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { useLearning } from '../hooks/useLearning';
import { useMyDecks } from '../hooks/useMyDecks';
import { useI18n } from '../i18n';
import { titleOf } from '../lib/languages';
import { EMPTY_SCHEDULE } from '../lib/schedule';
import { spacing, useTheme } from '../theme';
import Banner from './Banner';
import Button from './Button';
import Dialog from './Dialog';
import OrderSetup from './OrderSetup';
import TextField from './TextField';

/**
 * The order chosen once, and the only place to change it: that turns what is
 * learned next upside down, so it is asked for in so many words.
 */
export default function OrderSettings() {
  const { palette } = useTheme();
  const { t, meaningLanguage } = useI18n();
  const { details, schedule } = useMyDecks();
  const { learning, decide } = useLearning();
  const [step, setStep] = useState<'warning' | 'setup' | null>(null);
  const [typed, setTyped] = useState('');
  const word = t('order.changeWord');
  const order = learning?.order ? details.get(learning.order.deck_id ?? '') : undefined;
  const text = [styles.text, { color: palette.textMuted }];
  if (learning === null) return null;

  const open = () => {
    setTyped('');
    // There is nothing to upset before the first choice.
    setStep(learning.order ? 'warning' : 'setup');
  };

  return (
    <View style={styles.block} testID="order-settings">
      <Text style={[styles.current, { color: palette.text }]}>
        {learning.order === null
          ? t('order.notChosen')
          : learning.order.deck_id === null
            ? t('order.none')
            : order
              ? titleOf(order, meaningLanguage)
              : t('order.gone')}
      </Text>
      {learning.order?.start ? <Text style={text}>{t('order.startsAt', { kanji: learning.order.start })}</Text> : null}
      <Text style={text}>{t('order.settingsHint')}</Text>
      <View style={styles.row}>
        <Button variant="secondary" label={t(learning.order ? 'order.change' : 'order.choose')} onPress={open} />
      </View>

      <Dialog
        visible={step === 'warning'}
        title={t('order.changeTitle')}
        onClose={() => setStep(null)}
        footer={
          <>
            <Button variant="secondary" label={t('common.cancel')} onPress={() => setStep(null)} />
            <Button
              variant="danger"
              label={t('order.changeConfirm')}
              disabled={typed.trim().toLocaleLowerCase() !== word.toLocaleLowerCase()}
              onPress={() => setStep('setup')}
            />
          </>
        }
      >
        <Banner tone="error">{t('order.changeWarning')}</Banner>
        <Text style={text}>{t('order.changeKept')}</Text>
        <TextField
          label={t('order.typeToConfirm', { word })}
          value={typed}
          onChangeText={setTyped}
          autoCapitalize="none"
          autoCorrect={false}
        />
      </Dialog>
      <OrderSetup
        visible={step === 'setup'}
        decks={[...details.values()]}
        schedule={schedule ?? EMPTY_SCHEDULE}
        onClose={() => setStep(null)}
        onDecide={decide}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  current: { fontSize: 16, fontWeight: '700' },
  text: { fontSize: 14, lineHeight: 21 },
  row: { flexDirection: 'row' },
});
