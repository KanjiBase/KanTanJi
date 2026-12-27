/**
 * Checks what a browser cannot show: the room a phone's bars and keyboard
 * leave, and rows laid out by Yoga, the engine of the native apps, which
 * wraps differently from CSS.
 *
 *   npm run check:layout   # no server needed
 */

import { readdirSync, readFileSync } from 'node:fs';

import Yoga, { Direction, FlexDirection, Gutter, MeasureMode, Wrap } from 'yoga-layout';

import { headwordSize, menuPlace, withKeyboard, wrappingText } from '../src/lib/layout.ts';

let failures = 0;
function check(ok: boolean, label: string): void {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
}

const bars = { top: 40, right: 0, bottom: 48, left: 0 };

console.log('keyboard');
check(withKeyboard(bars, 0, true) === bars, 'without a keyboard only the bars take room');
check(withKeyboard(bars, 300, true).bottom === 348, 'Android measures the keyboard from its navigation bar');
check(withKeyboard(bars, 300, false).bottom === 300, 'iOS measures it from the bottom of the screen');

console.log('dropdown');
const high = menuPlace({ y: 100, height: 48 }, 900, bars);
check(high.top === 152 && high.maxHeight === 320, 'opens under its button');
const low = menuPlace({ y: 700, height: 48 }, 900, bars);
check(low.bottom === 204 && low.top === undefined, 'opens above a button that sits low');
const typing = withKeyboard(bars, 350, true);
const middle = menuPlace({ y: 400, height: 48 }, 900, typing);
check(middle.bottom === 504 && middle.maxHeight === 320, 'moves above its button when the keyboard comes up');
const covered = menuPlace({ y: 700, height: 48 }, 900, typing);
check(covered.bottom === typing.bottom, 'stays above the keyboard when its button is under it');
const short = menuPlace({ y: 200, height: 48 }, 500, typing);
check((short.bottom ?? 0) >= typing.bottom && short.maxHeight <= 500 - typing.bottom - bars.top, 'fits what is left');

console.log('wrapping');
function row(width: number, buttons: number) {
  const box = (w: number) => {
    const node = Yoga.Node.create();
    node.setMeasureFunc((available, mode) => ({
      width: mode === MeasureMode.Undefined ? w : Math.min(w, available),
      height: 30,
    }));
    return node;
  };
  const style = wrappingText(280);
  const text = Yoga.Node.create();
  text.setFlexGrow(Number(style.flexGrow));
  text.setFlexShrink(Number(style.flexShrink));
  text.setFlexBasis(Number(style.flexBasis));
  text.setMaxWidth(style.maxWidth as '100%');
  text.insertChild(box(400), 0);
  const action = box(buttons);
  const parent = Yoga.Node.create();
  parent.setFlexDirection(FlexDirection.Row);
  parent.setFlexWrap(Wrap.Wrap);
  parent.setGap(Gutter.All, 12);
  parent.setWidth(width);
  parent.insertChild(text, 0);
  parent.insertChild(action, 1);
  parent.calculateLayout(width, undefined, Direction.LTR);
  return { text: text.getComputedLayout(), action: action.getComputedLayout() };
}
const phone = row(361, 300);
check(phone.text.width === 361 && phone.action.top > 0, 'on a phone the buttons go under the title');
const small = row(240, 200);
check(small.text.width === 240, 'the title is never wider than a small phone');
const desktop = row(900, 300);
check(desktop.action.top === 0 && desktop.text.width === 588, 'on a desktop they stay beside it');

const src = new URL('../src/', import.meta.url);
const squeezed = readdirSync(src, { recursive: true, encoding: 'utf8' })
  .filter((file) => file.endsWith('.tsx'))
  .flatMap((file) =>
    [...readFileSync(new URL(file.replaceAll('\\', '/'), src), 'utf8').matchAll(/\{[^{}]*\}/g)]
      .map(([style]) => style)
      .filter((style) => /flexGrow: [1-9]/.test(style) && /flexShrink: [1-9]/.test(style) && /flexBasis: [1-9]/.test(style))
      .map((style) => `${file}: ${style}`),
  );
check(squeezed.length === 0, `no style has a flexBasis the phone ignores ${squeezed.join(' ')}`);

console.log('--- a word shown on its own ---');
check(headwordSize('学校', 300, 52) === 52, 'a short word at full size');
check(headwordSize('おとぎばなし', 280, 52) === 46, 'a long one smaller, to fit on one line');
check(headwordSize('アイスクリームショップ', 280, 52) === 26, 'but never under half');

if (failures > 0) {
  console.log(`\n${failures} failed`);
  process.exit(1);
}
console.log('\nall passed');
