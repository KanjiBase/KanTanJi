import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import AnswerOption, { type AnswerState } from '../components/AnswerOption';
import Banner from '../components/Banner';
import Button from '../components/Button';
import Card from '../components/Card';
import OptionRow from '../components/OptionRow';
import PageHeader from '../components/PageHeader';
import Screen from '../components/Screen';
import { useGarden } from '../context/GardenContext';
import type { AnswerResult, GameApi, GameQuestion, SessionFinished } from '../games/api/types';
import { GameApiError } from '../games/api/types';
import { leading, LIVES, resolve, startRun, tick, WAVES, type Run, type Tower } from '../games/tower/logic';
import { loadBoard } from '../games/tower/loadBoard';
import type TowerBoardType from '../games/tower/TowerBoard';
import { TICK_MS } from '../games/tower/ticks';
import { useGameApi, type GameApiMode } from '../games/useGameApi';
import { useDeal } from '../hooks/useDeal';
import { useI18n } from '../i18n';
import { spacing, useTheme } from '../theme';

const ITEMS = 12;
const BADGES = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];
/** How long the answer stays on screen before the game goes on. */
const FEEDBACK_MS = 1400;
const SKILL: Record<Tower, 'reading' | 'meaning'> = { archer: 'reading', mage: 'meaning' };

type Phase = 'idle' | 'loading' | 'playing' | 'question' | 'over' | 'error';
type Asking = { tower: Tower; enemyId: number; question: GameQuestion; result: AnswerResult | null; picked: string | null };

/**
 * Tower defence, the first game on the game API (`games/api`). Enemies walk
 * the path, one per word of the session; the archer brings one down for its
 * reading, the mage for its meaning. A miss comes back in the next wave.
 * Played on the device by default, offline, and handed in like practice.
 */
export default function TowerScreen() {
  const { palette } = useTheme();
  const { t } = useI18n();
  const { width: screenWidth } = useWindowDimensions();
  const { refresh: refreshGarden } = useGarden();
  const readDeal = useDeal();
  const [mode, setMode] = useState<GameApiMode>('local');
  const api: GameApi = useGameApi(mode);

  const [Board, setBoard] = useState<typeof TowerBoardType | null>(null);
  const [phase, setPhase] = useState<Phase>('idle');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [asking, setAsking] = useState<Asking | null>(null);
  const [firing, setFiring] = useState<Tower | null>(null);
  const [outcome, setOutcome] = useState<SessionFinished | null>(null);
  const run = useRef<Run | null>(null);
  const session = useRef<{ id: string; items: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    loadBoard().then(
      (loaded) => !cancelled && setBoard(() => loaded),
      () => !cancelled && setError(t('tower.noBoard')),
    );
    return () => {
      cancelled = true;
    };
  }, [t]);

  const finish = useCallback(async () => {
    const current = session.current;
    if (!current) return;
    try {
      setOutcome(await api.finish(current.id));
      void refreshGarden();
    } catch (err) {
      setError(err instanceof GameApiError ? err.message : t('common.unknownError'));
    }
    setPhase('over');
  }, [api, refreshGarden, t]);

  // The game moves only while nobody is answering.
  useEffect(() => {
    if (phase !== 'playing') return;
    const timer = setInterval(() => {
      const current = run.current;
      if (!current || !session.current) return;
      const events = tick(current, TICK_MS, session.current.items);
      setVersion((value) => value + 1);
      if (events.some((event) => event.kind === 'over')) void finish();
    }, TICK_MS);
    return () => clearInterval(timer);
  }, [phase, finish]);

  const start = async () => {
    setError(null);
    setNotice(null);
    setOutcome(null);
    setPhase('loading');
    try {
      const deal = readDeal ? await readDeal(ITEMS) : null;
      const deckIds = [...new Set((deal?.sources ?? []).map((source) => source.deck.id))].slice(0, 5);
      if (!deckIds.length) {
        setError(t('tower.noDecks'));
        setPhase('error');
        return;
      }
      const started = await api.start({
        app: 'tower',
        deck_ids: deckIds,
        size: ITEMS,
        skills: ['reading', 'meaning'],
        forms: ['choice'],
        mix: 'mixed',
      });
      session.current = { id: started.session_id, items: started.items.length };
      run.current = startRun(started.items.map((item) => item.item));
      setVersion((value) => value + 1);
      setPhase('playing');
    } catch (err) {
      setError(err instanceof GameApiError ? err.message : t('common.unknownError'));
      setPhase('error');
    }
  };

  const fire = async (tower: Tower) => {
    const current = run.current;
    if (!current || !session.current || phase !== 'playing') return;
    const target = leading(current);
    if (!target) {
      setNotice(t('tower.noTarget'));
      return;
    }
    setNotice(null);
    setPhase('question');
    try {
      const question = await api.ask(session.current.id, { item: target.item, skill: SKILL[tower], form: 'choice' });
      setAsking({ tower, enemyId: target.id, question, result: null, picked: null });
    } catch (err) {
      const status = err instanceof GameApiError ? err.status : 0;
      setNotice(t(status === 422 ? 'tower.cannotAsk' : status === 429 ? 'tower.enough' : 'common.unknownError'));
      setPhase('playing');
    }
  };

  const pick = async (optionId: string) => {
    if (!asking || asking.result || !session.current || !run.current) return;
    const result = await api.answer(session.current.id, { question_id: asking.question.question_id, option_id: optionId });
    setAsking({ ...asking, result, picked: optionId });
    const right = result.credit >= 1;
    resolve(run.current, asking.enemyId, right, result.solution.surface);
    if (right) setFiring(asking.tower);
    setTimeout(() => {
      setFiring(null);
      setAsking(null);
      setVersion((value) => value + 1);
      setPhase('playing');
    }, FEEDBACK_MS);
  };

  const boardWidth = Math.min(screenWidth - spacing.lg * 2, 720);
  const boardHeight = Math.round(boardWidth * 0.62);
  const colors = useMemo(
    () => ({
      ground: palette.surfaceAlt,
      path: palette.border,
      archer: palette.primary,
      mage: palette.success,
      enemy: palette.danger,
      lead: palette.warning,
      ring: palette.text,
    }),
    [palette],
  );

  const current = run.current;
  const lead = current ? leading(current) : null;
  const stateOf = (optionId: string): AnswerState => {
    if (!asking?.result) return 'idle';
    if (optionId === asking.result.solution.correct_option_id) return 'revealed';
    if (optionId === asking.picked) return 'incorrect';
    return 'muted';
  };

  return (
    <Screen>
      <PageHeader title={t('tower.title')} subtitle={t('tower.subtitle')} />

      {__DEV__ ? (
        <OptionRow<GameApiMode>
          selected={mode}
          onSelect={setMode}
          choices={[
            { value: 'local', label: t('tower.local') },
            { value: 'server', label: t('tower.server') },
          ]}
        />
      ) : null}

      {error ? <Banner tone="error">{error}</Banner> : null}

      {current && phase !== 'idle' ? (
        <View style={styles.status}>
          <Text style={[styles.stat, { color: palette.text }]}>{t('tower.wave', { wave: Math.max(1, current.wave), total: WAVES })}</Text>
          <Text style={[styles.stat, { color: palette.text }]}>{t('tower.lives', { lives: current.lives, total: LIVES })}</Text>
          <Text style={[styles.stat, { color: palette.text }]}>{t('tower.defeated', { count: current.defeated })}</Text>
        </View>
      ) : null}

      {Board && current ? (
        <View style={styles.board}>
          <Board
            run={current}
            version={version}
            width={boardWidth}
            height={boardHeight}
            colors={colors}
            leadId={lead?.id ?? null}
            firing={firing}
          />
        </View>
      ) : !Board && !error ? (
        <ActivityIndicator />
      ) : null}

      {notice ? <Banner>{notice}</Banner> : null}

      {phase === 'playing' ? (
        <View style={styles.towers}>
          <Button label={t('tower.archer')} onPress={() => void fire('archer')} style={styles.tower} />
          <Button label={t('tower.mage')} variant="secondary" onPress={() => void fire('mage')} style={styles.tower} />
        </View>
      ) : null}

      {asking ? (
        <Card>
          <View style={styles.question}>
            <Text style={[styles.task, { color: palette.textMuted }]}>
              {t(asking.tower === 'archer' ? 'quiz.whatReading' : 'quiz.whatMeaning')}
            </Text>
            <Text style={[styles.word, { color: palette.text }]}>{asking.question.prompt.surface}</Text>
            {asking.result ? (
              <Text style={{ color: asking.result.credit >= 1 ? palette.success : palette.danger }}>
                {asking.result.credit >= 1
                  ? t('tower.hit')
                  : t('tower.missed', {
                      word: asking.result.solution.surface,
                      answer: asking.tower === 'archer' ? asking.result.solution.reading : asking.result.solution.meaning,
                    })}
              </Text>
            ) : null}
            {asking.question.options.map((option, place) => (
              <AnswerOption
                key={option.id}
                label={option.text}
                badge={BADGES[place] ?? String(place + 1)}
                state={stateOf(option.id)}
                disabled={asking.result !== null}
                onPress={() => void pick(option.id)}
              />
            ))}
          </View>
        </Card>
      ) : null}

      {phase === 'idle' || phase === 'error' ? (
        <Button label={t('tower.start')} onPress={() => void start()} disabled={!Board || !readDeal} />
      ) : null}
      {phase === 'loading' ? <ActivityIndicator /> : null}

      {phase === 'over' ? (
        <Card>
          <View style={styles.question}>
            <Text style={[styles.word, { color: palette.text }]}>
              {current && current.lives > 0 ? t('tower.won') : t('tower.lost')}
            </Text>
            {outcome ? (
              <Text style={{ color: palette.text }}>{t('tower.reward', { amount: outcome.rewards[0]?.amount ?? 0 })}</Text>
            ) : null}
            {outcome?.capped ? <Text style={{ color: palette.textMuted }}>{t('tower.capped')}</Text> : null}
            <Button label={t('tower.again')} onPress={() => void start()} />
          </View>
        </Card>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  status: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.lg },
  stat: { fontSize: 15, fontWeight: '700' },
  board: { alignItems: 'center' },
  towers: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  tower: { flexGrow: 1, flexBasis: 140 },
  question: { gap: spacing.md },
  task: { fontSize: 13, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.6 },
  word: { fontSize: 32, fontWeight: '800' },
});
