import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Line, Polyline } from 'react-native-svg';

import { useI18n } from '../../i18n';
import { radius, spacing, useTheme } from '../../theme';
import type { SeriesPoint } from '../../types';
import { percent, shortDay } from './format';

type Props = { series: SeriesPoint[]; bucket: 'day' | 'week' };

const AXIS = 40;
const COLUMNS_HEIGHT = 120;
const LINE_HEIGHT = 100;

/**
 * Activity over time, as two charts on one time axis: how much was answered
 * (columns) and how much of it was right (a line, 0–100 %). Two charts rather
 * than one with two scales, so neither number is read against the other's
 * axis. Hovering — or tapping, on a touch screen — a period marks it in both
 * and spells it out above them; the table view lists every period.
 */
export default function SeriesCharts({ series, bucket }: Props) {
  const { palette } = useTheme();
  const { t, language } = useI18n();
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);

  const plot = Math.max(0, width - AXIS);
  const slot = series.length ? plot / series.length : 0;
  const barWidth = Math.max(2, Math.min(24, slot - 2));
  const top = niceMax(Math.max(0, ...series.map((point) => point.answers)));

  const point = hover !== null ? series[hover] : null;
  const label = (p: SeriesPoint) =>
    bucket === 'week' ? t('stats.weekOf', { date: shortDay(p.start, language) }) : shortDay(p.start, language);
  const readout = point
    ? `${label(point)}: ${t('stats.answersCount', { count: point.answers })}${
        point.accuracy !== null ? ` · ${t('stats.rightShare', { value: percent(point.accuracy, language) })}` : ''
      }`
    : t('stats.chartHint');

  const xLabels = series.length
    ? [0, Math.floor((series.length - 1) / 2), series.length - 1].filter((v, i, all) => all.indexOf(v) === i)
    : [];

  // The accuracy line, broken where a period had no answers.
  const runs: string[][] = [];
  let run: string[] = [];
  series.forEach((p, index) => {
    if (p.accuracy === null) {
      if (run.length) runs.push(run);
      run = [];
      return;
    }
    run.push(`${index * slot + slot / 2},${LINE_HEIGHT - p.accuracy * LINE_HEIGHT}`);
  });
  if (run.length) runs.push(run);

  const overlay = (height: number) => (
    <View style={[StyleSheet.absoluteFill, styles.overlay, { height }]}>
      {series.map((p, index) => (
        <Pressable
          key={p.start}
          accessibilityLabel={`${label(p)}: ${t('stats.answersCount', { count: p.answers })}`}
          onHoverIn={() => setHover(index)}
          onHoverOut={() => setHover((current) => (current === index ? null : current))}
          onPressIn={() => setHover(index)}
          style={{ width: slot, height }}
        />
      ))}
    </View>
  );

  const crosshair = (height: number) =>
    hover !== null ? (
      <View
        pointerEvents="none"
        style={[styles.crosshair, { left: hover * slot + slot / 2, height, backgroundColor: palette.textMuted }]}
      />
    ) : null;

  return (
    <View style={styles.wrapper}>
      <View style={styles.head}>
        <Text style={[styles.readout, { color: point ? palette.text : palette.textMuted }]} numberOfLines={2}>
          {readout}
        </Text>
        <Pressable accessibilityRole="button" onPress={() => setAsTable(!asTable)}>
          <Text style={[styles.toggle, { color: palette.primary }]}>
            {asTable ? t('stats.showChart') : t('stats.showTable')}
          </Text>
        </Pressable>
      </View>

      {asTable ? (
        <View style={[styles.table, { borderColor: palette.border }]}>
          <View style={[styles.tableRow, { borderColor: palette.border }]}>
            <Text style={[styles.cell, styles.cellWide, styles.th, { color: palette.textMuted }]}>
              {bucket === 'week' ? t('stats.week') : t('stats.day')}
            </Text>
            <Text style={[styles.cell, styles.th, { color: palette.textMuted }]}>{t('stats.answers')}</Text>
            <Text style={[styles.cell, styles.th, { color: palette.textMuted }]}>{t('stats.accuracy')}</Text>
          </View>
          {series
            .filter((p) => p.answers > 0)
            .map((p) => (
              <View key={p.start} style={[styles.tableRow, { borderColor: palette.border }]}>
                <Text style={[styles.cell, styles.cellWide, { color: palette.text }]}>{label(p)}</Text>
                <Text style={[styles.cell, styles.num, { color: palette.text }]}>{p.answers}</Text>
                <Text style={[styles.cell, styles.num, { color: palette.text }]}>{percent(p.accuracy, language)}</Text>
              </View>
            ))}
        </View>
      ) : (
        <View onLayout={(event) => setWidth(event.nativeEvent.layout.width)}>
          {/* -- answers ------------------------------------------------ */}
          <Text style={[styles.chartTitle, { color: palette.textMuted }]}>
            {bucket === 'week' ? t('stats.answersPerWeek') : t('stats.answersPerDay')}
          </Text>
          <View style={styles.chartRow}>
            <View style={[styles.axis, { height: COLUMNS_HEIGHT }]}>
              <Text style={[styles.tick, { color: palette.textMuted }]}>{top}</Text>
              <Text style={[styles.tick, { color: palette.textMuted }]}>0</Text>
            </View>
            <View style={{ width: plot, height: COLUMNS_HEIGHT }}>
              <View style={[styles.grid, { top: 0, backgroundColor: palette.border }]} />
              <View style={[styles.grid, { top: COLUMNS_HEIGHT / 2, backgroundColor: palette.border }]} />
              <View style={[styles.baseline, { backgroundColor: palette.textMuted }]} />
              <View style={styles.columns}>
                {series.map((p, index) => (
                  <View key={p.start} style={[styles.slot, { width: slot }]}>
                    {p.answers > 0 ? (
                      <View
                        style={{
                          width: barWidth,
                          height: Math.max(2, (p.answers / top) * COLUMNS_HEIGHT),
                          backgroundColor: palette.primary,
                          opacity: hover === null || hover === index ? 1 : 0.45,
                          borderTopLeftRadius: Math.min(4, barWidth / 2),
                          borderTopRightRadius: Math.min(4, barWidth / 2),
                        }}
                      />
                    ) : null}
                  </View>
                ))}
              </View>
              {crosshair(COLUMNS_HEIGHT)}
              {overlay(COLUMNS_HEIGHT)}
            </View>
          </View>

          {/* -- accuracy ----------------------------------------------- */}
          <Text style={[styles.chartTitle, styles.secondTitle, { color: palette.textMuted }]}>
            {t('stats.accuracyOverTime')}
          </Text>
          <View style={styles.chartRow}>
            <View style={[styles.axis, { height: LINE_HEIGHT }]}>
              <Text style={[styles.tick, { color: palette.textMuted }]}>{percent(1, language)}</Text>
              <Text style={[styles.tick, { color: palette.textMuted }]}>{percent(0.5, language)}</Text>
              <Text style={[styles.tick, { color: palette.textMuted }]}>{percent(0, language)}</Text>
            </View>
            <View style={{ width: plot, height: LINE_HEIGHT }}>
              {plot > 0 ? (
                <Svg width={plot} height={LINE_HEIGHT} style={styles.svg}>
                  <Line x1={0} x2={plot} y1={0.5} y2={0.5} stroke={palette.border} strokeWidth={1} />
                  <Line x1={0} x2={plot} y1={LINE_HEIGHT / 2} y2={LINE_HEIGHT / 2} stroke={palette.border} strokeWidth={1} />
                  <Line x1={0} x2={plot} y1={LINE_HEIGHT - 0.5} y2={LINE_HEIGHT - 0.5} stroke={palette.textMuted} strokeWidth={1} />
                  {runs.map((points, index) =>
                    points.length > 1 ? (
                      <Polyline
                        key={index}
                        points={points.join(' ')}
                        fill="none"
                        stroke={palette.primary}
                        strokeWidth={2}
                        strokeLinejoin="round"
                        strokeLinecap="round"
                      />
                    ) : null,
                  )}
                  {series.map((p, index) =>
                    p.accuracy !== null ? (
                      <Circle
                        key={p.start}
                        cx={index * slot + slot / 2}
                        cy={Math.min(LINE_HEIGHT - 5, Math.max(5, LINE_HEIGHT - p.accuracy * LINE_HEIGHT))}
                        r={hover === index ? 5 : 4}
                        fill={palette.primary}
                        stroke={palette.surface}
                        strokeWidth={2}
                      />
                    ) : null,
                  )}
                </Svg>
              ) : null}
              {crosshair(LINE_HEIGHT)}
              {overlay(LINE_HEIGHT)}
            </View>
          </View>

          <View style={[styles.xAxis, { marginLeft: AXIS, width: plot }]}>
            {xLabels.map((index) => (
              <Text
                key={index}
                style={[
                  styles.tick,
                  styles.xTick,
                  {
                    color: palette.textMuted,
                    left: Math.min(Math.max(0, index * slot + slot / 2 - 30), Math.max(0, plot - 60)),
                  },
                ]}
              >
                {shortDay(series[index].start, language)}
              </Text>
            ))}
          </View>
        </View>
      )}
    </View>
  );
}

/** A round axis top: 7 → 8, 23 → 25, 140 → 150. */
function niceMax(value: number): number {
  if (value <= 4) return 4;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  for (const step of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) {
    if (step * magnitude >= value) return step * magnitude;
  }
  return 10 * magnitude;
}

const styles = StyleSheet.create({
  wrapper: { gap: spacing.md },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', gap: spacing.md },
  readout: { flex: 1, fontSize: 14, lineHeight: 20, fontWeight: '600', minHeight: 20 },
  toggle: { fontSize: 13, fontWeight: '700' },
  chartTitle: { fontSize: 12, fontWeight: '700', marginBottom: spacing.xs },
  secondTitle: { marginTop: spacing.lg },
  chartRow: { flexDirection: 'row' },
  axis: { width: AXIS, justifyContent: 'space-between', paddingRight: spacing.xs },
  tick: { fontSize: 11, fontVariant: ['tabular-nums'] },
  grid: { position: 'absolute', left: 0, right: 0, height: 1 },
  baseline: { position: 'absolute', left: 0, right: 0, bottom: 0, height: 1 },
  columns: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, flexDirection: 'row', alignItems: 'flex-end' },
  slot: { alignItems: 'center', justifyContent: 'flex-end' },
  svg: { position: 'absolute', left: 0, top: 0 },
  crosshair: { position: 'absolute', top: 0, width: 1, opacity: 0.6 },
  overlay: { flexDirection: 'row' },
  xAxis: { height: 18, marginTop: spacing.xs },
  xTick: { position: 'absolute', width: 60, textAlign: 'center' },
  table: { borderWidth: 1, borderRadius: radius.md, overflow: 'hidden' },
  tableRow: { flexDirection: 'row', borderBottomWidth: 1, paddingHorizontal: spacing.md, paddingVertical: 6 },
  cell: { flex: 1, fontSize: 13 },
  cellWide: { flex: 2 },
  th: { fontWeight: '700', fontSize: 12 },
  num: { fontVariant: ['tabular-nums'] },
});
