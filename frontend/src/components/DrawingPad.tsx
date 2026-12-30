import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, PanResponder, Platform, StyleSheet, Text, View } from 'react-native';
import Svg, { G, Line, Path, Polyline } from 'react-native-svg';

import { useStrokes } from '../hooks/useStrokes';
import { useI18n } from '../i18n';
import { BASELINE, isStroke, SQUARE, toSquare, type Point } from '../lib/strokes';
import { radius, spacing, useTheme } from '../theme';
import Button from './Button';

/** After this many tries at a stroke, it is shown. */
const TRIES = 2;
const SHOW_STROKE_MS = 450;
const PEN = 44;

type Props = {
  character: string;
  /** Begin with the kanji faintly under the pen. */
  outline: boolean;
  /** Show it whole; nothing more is drawn. */
  revealed: boolean;
  /** Every stroke is there. */
  onDrawn(): void;
};

/** The browser must not take a finger on the pad for scrolling the page. */
const OWN_TOUCH = Platform.OS === 'web' ? ({ touchAction: 'none', userSelect: 'none', cursor: 'crosshair' } as object) : null;

const pointsOf = (line: readonly Point[]) => line.map((point) => point.join(',')).join(' ');

/**
 * Where a kanji is written, stroke by stroke. A stroke in its place is drawn
 * over neatly; another one goes away again, and nothing keeps count of those.
 */
export default function DrawingPad({ character, outline, revealed, onDrawn }: Props) {
  const { palette } = useTheme();
  const { t } = useI18n();
  const data = useStrokes(character);
  const [size, setSize] = useState(0);
  const [placed, setPlaced] = useState(0);
  const [tries, setTries] = useState(0);
  const [line, setLine] = useState<Point[]>([]);
  //-- What was drawn when there is nothing to compare it with.
  const [free, setFree] = useState<Point[][]>([]);
  const [outlined, setOutlined] = useState(outline);
  //-- How many strokes "Show me" has shown so far; `null` when it is not showing.
  const [showing, setShowing] = useState<number | null>(null);

  const count = data?.strokes.length ?? 0;
  useEffect(() => {
    if (showing === null) return;
    const timer = setTimeout(() => setShowing(showing < count ? showing + 1 : null), showing < count ? SHOW_STROKE_MS : 2 * SHOW_STROKE_MS);
    return () => clearTimeout(timer);
  }, [showing, count]);

  const finish = (drawn: Point[]) => {
    setLine([]);
    if (!data) {
      if (drawn.length > 1) setFree((lines) => [...lines, drawn]);
      return;
    }
    if (placed >= count) return;
    if (!isStroke(drawn, data.medians[placed])) {
      // A touch by accident is not a try.
      if (drawn.length > 1) setTries((before) => before + 1);
      return;
    }
    setTries(0);
    setPlaced(placed + 1);
    if (placed + 1 === count) onDrawn();
  };

  const drawing = useRef<{ from: [number, number]; points: Point[] }>({ from: [0, 0], points: [] });
  const live = useRef({ size, finish });
  live.current = { size, finish };
  const responder = useMemo(() => {
    const end = () => {
      const { points } = drawing.current;
      drawing.current.points = [];
      live.current.finish(points);
    };
    return PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: ({ nativeEvent: { locationX, locationY } }) => {
        drawing.current = { from: [locationX, locationY], points: [toSquare(locationX, locationY, live.current.size)] };
        setLine(drawing.current.points);
      },
      // From where it began: under a moving finger `locationX` is of whatever
      // is there, not always of the pad.
      onPanResponderMove: (_event, { dx, dy }) => {
        const { from, points } = drawing.current;
        drawing.current.points = [...points, toSquare(from[0] + dx, from[1] + dy, live.current.size)];
        setLine(drawing.current.points);
      },
      onPanResponderRelease: end,
      onPanResponderTerminate: end,
    });
  }, []);

  const busy = revealed || showing !== null || data === undefined;
  const inked = revealed ? count : (showing ?? placed);
  const hinted = !busy && tries >= TRIES && placed < count;
  const penLine = { fill: 'none', stroke: palette.text, strokeWidth: PEN, strokeLinecap: 'round', strokeLinejoin: 'round' } as const;

  return (
    <View style={styles.wrap}>
      <View
        testID="drawing-pad"
        accessible
        accessibilityRole="image"
        accessibilityLabel={t('draw.pad')}
        onLayout={({ nativeEvent: { layout } }) => setSize(layout.width)}
        style={[styles.pad, { borderColor: palette.border, backgroundColor: palette.surface }, OWN_TOUCH]}
        {...(busy ? null : responder.panHandlers)}
      >
        {data === undefined ? (
          <ActivityIndicator color={palette.primary} />
        ) : (
          <Svg width="100%" height="100%" viewBox={`0 0 ${SQUARE} ${SQUARE}`} pointerEvents="none">
            {[
              [SQUARE / 2, 0, SQUARE / 2, SQUARE],
              [0, SQUARE / 2, SQUARE, SQUARE / 2],
            ].map(([x1, y1, x2, y2]) => (
              <Line key={x1} x1={x1} y1={y1} x2={x2} y2={y2} stroke={palette.border} strokeWidth={4} strokeDasharray="24 24" />
            ))}
            <G transform={`translate(0 ${BASELINE}) scale(1 -1)`}>
              {data?.strokes.map((path, index) =>
                index < inked ? (
                  <Path key={index} d={path} fill={palette.text} />
                ) : hinted && index === placed ? (
                  <Path key={index} d={path} fill={palette.primary} opacity={0.6} />
                ) : outlined ? (
                  <Path key={index} d={path} fill={palette.textMuted} opacity={0.25} />
                ) : null,
              )}
              {free.map((points, index) => (
                <Polyline key={index} points={pointsOf(points)} {...penLine} />
              ))}
              {line.length > 1 ? <Polyline points={pointsOf(line)} {...penLine} /> : null}
            </G>
          </Svg>
        )}
      </View>
      {data === null ? <Text style={[styles.note, { color: palette.textMuted }]}>{t('draw.unknown')}</Text> : null}
      {revealed ? null : (
        <View style={styles.tools}>
          <Button
            size="sm"
            variant="ghost"
            label={t('draw.undo')}
            disabled={busy || (data ? placed === 0 : free.length === 0)}
            onPress={() => {
              setTries(0);
              if (data) setPlaced(placed - 1);
              else setFree(free.slice(0, -1));
            }}
          />
          {data ? (
            <>
              <Button size="sm" variant="ghost" label={t(outlined ? 'draw.hideOutline' : 'draw.showOutline')} onPress={() => setOutlined(!outlined)} />
              <Button size="sm" variant="ghost" label={t('draw.showMe')} disabled={busy} onPress={() => setShowing(0)} />
            </>
          ) : null}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', gap: spacing.sm, alignSelf: 'stretch' },
  pad: {
    width: '100%',
    maxWidth: 300,
    aspectRatio: 1,
    borderWidth: 1,
    borderRadius: radius.lg,
    overflow: 'hidden',
    justifyContent: 'center',
  },
  tools: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.xs },
  note: { fontSize: 13, textAlign: 'center' },
});
