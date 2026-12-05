import { useMemo, useRef } from 'react';
import {
  PanResponder,
  Platform,
  type GestureResponderEvent,
  type GestureResponderHandlers,
  type PanResponderGestureState,
} from 'react-native';

/** Points a finger must travel sideways before the swipe is taken from the page. */
const CLAIM_AFTER = 12;
/** A swipe at least this long opens (or closes) the menu when the finger lifts… */
const COMMIT_DISTANCE = 56;
/** …and so does a shorter one, from this long, if it is quick (points per ms). */
const COMMIT_SHORT = 24;
const COMMIT_SPEED = 0.3;

type DomTarget = { tagName?: string; isContentEditable?: boolean };

/**
 * Whether the gesture is a finger on the page. On the web, react-native-web
 * also reports mouse drags as gestures, and a mouse drag sideways selects text,
 * so only touches count there; and a swipe inside a text field moves its
 * cursor. A native app is touched only by fingers.
 */
function isFingerOnPage(event: GestureResponderEvent): boolean {
  if (Platform.OS !== 'web') return true;
  const native = event.nativeEvent as unknown as { type?: string; target?: DomTarget | null };
  if (!native.type?.startsWith('touch')) return false;
  const target = native.target;
  return target?.tagName !== 'INPUT' && target?.tagName !== 'TEXTAREA' && !target?.isContentEditable;
}

/**
 * The phone's menu gesture: a swipe from left to right opens the sidebar, and
 * one back from right to left closes it. Spread the handlers on a view that
 * holds the whole page.
 *
 * - The swipe is claimed in the *capture* phase, so it works over buttons and
 *   tiles too: a press that turns into a sideways swipe is cancelled, not
 *   pressed. A view that holds on to its own drag (the garden's plants) refuses
 *   to give it up, and keeps it.
 * - Only a clearly sideways movement counts (twice as much across as up or
 *   down), so scrolling a page is never taken for it.
 * - Dialogs are modals, rendered outside the page, so a swipe inside one does
 *   not reach these handlers.
 * - On Android the system keeps a strip along the left edge for its own back
 *   gesture, so a swipe has to start a little way into the screen.
 */
export function useSidebarSwipe(
  enabled: boolean,
  open: boolean,
  setOpen: (open: boolean) => void,
): GestureResponderHandlers {
  // The responder is made once; it reads the current values from here.
  const current = useRef({ enabled, open, setOpen });
  current.current = { enabled, open, setOpen };

  return useMemo(() => {
    /** Movement in the direction that would change the menu: right to open, left to close. */
    const toward = (gesture: PanResponderGestureState) =>
      current.current.open ? -gesture.dx : gesture.dx;

    return PanResponder.create({
      onMoveShouldSetPanResponderCapture: (event, gesture) =>
        current.current.enabled &&
        toward(gesture) > CLAIM_AFTER &&
        Math.abs(gesture.dx) > 2 * Math.abs(gesture.dy) &&
        isFingerOnPage(event),
      onPanResponderRelease: (_event, gesture) => {
        const { open, setOpen } = current.current;
        const distance = toward(gesture);
        const speed = open ? -gesture.vx : gesture.vx;
        if (distance >= COMMIT_DISTANCE || (distance >= COMMIT_SHORT && speed >= COMMIT_SPEED)) {
          setOpen(!open);
        }
      },
    }).panHandlers;
  }, []);
}
