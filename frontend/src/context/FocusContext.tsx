import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';

import * as teaching from '../api/teaching';
import { focusedClass } from '../lib/focus';
import { latestOnly } from '../lib/latest';
import type { FocusChoice } from '../lib/preferences';
import { cachedClassrooms } from '../offline/cache';
import { onPreferencesChanged, readPreference, writePreference } from '../offline/preferences';
import type { Classroom } from '../types';
import { useAuth } from './AuthContext';
import { useNetwork } from './NetworkContext';
import { useSync } from './SyncContext';

type FocusValue = {
  /** Your classes; null until they are known, on this device or from the server. */
  classrooms: Classroom[] | null;
  /**
   * The class being studied for: null is all of your study. Undefined while it
   * is not known yet, so a page does not open on everything and then jump.
   */
  focused: Classroom | null | undefined;
  /** Study for this class (null: for everything), here and on your other devices. */
  setFocus: (classroomId: string | null) => void;
  /** Read the classes again, after changing one. */
  refresh: () => Promise<void>;
};

/** `setTimeout` fires at once when asked to wait longer than this. */
const LONGEST_WAIT = 2 ** 31 - 1;
/** The device's clock may run ahead of the server's: then it asks again after this. */
const ASK_AGAIN = 60_000;

const FocusContext = createContext<FocusValue | null>(null);

/** One account's classes and choice; `settled` once the server answered or could not. */
type Loaded = {
  userId: string | null;
  classrooms: Classroom[] | null;
  choice: FocusChoice | null;
  settled: boolean;
};

/** Which class the learner is studying for, for every page that follows it. */
export function FocusProvider({ children }: { children: React.ReactNode }) {
  const { user, isRestoring } = useAuth();
  const { version, requestSync, autoAllowed, syncNow } = useSync();
  const { isOnline } = useNetwork();
  const userId = user?.id ?? null;
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const account = useRef(userId);
  account.current = userId;
  //-- Counts the learner's own picks: one made while the stored choice is
  //-- being read is newer than it.
  const picks = useRef(0);

  const update = useCallback((owner: string | null, patch: Partial<Loaded>) => {
    if (account.current !== owner) return;
    setLoaded((current) => ({
      ...(current?.userId === owner ? current : { userId: owner, classrooms: null, choice: null, settled: false }),
      ...patch,
    }));
  }, []);

  // Asked again after a class was made or changed, while an older answer may be on its way.
  const ask = useRef(latestOnly()).current;
  const fetchClasses = useCallback(async () => {
    const stillCounts = ask();
    try {
      const classrooms = await teaching.listClassrooms();
      if (stillCounts()) update(userId, { classrooms, settled: true });
    } catch {
      // Neither the server nor the device could say: the pages work without a class.
      update(userId, { settled: true });
    }
  }, [userId, update, ask]);

  const readChoice = useCallback(async () => {
    const before = picks.current;
    const choice = await readPreference('focus', userId);
    if (picks.current === before) update(userId, { choice });
  }, [userId, update]);
  // Chosen on another device: known here as soon as it arrives.
  useEffect(() => onPreferencesChanged(() => void readChoice()), [readChoice]);

  useEffect(() => {
    if (isRestoring) return;
    if (userId === null) {
      update(null, { classrooms: [], choice: null, settled: true });
      return;
    }
    void (async () => {
      const [saved] = await Promise.all([cachedClassrooms(), readChoice()]);
      if (saved) update(userId, { classrooms: saved });
      await fetchClasses();
    })();
  }, [userId, isRestoring, version, update, readChoice, fetchClasses]);

  const setFocus = useCallback(
    (classroomId: string | null) => {
      const choice = { classroom_id: classroomId };
      picks.current += 1;
      update(userId, { choice });
      void writePreference('focus', choice, userId).then(requestSync);
    },
    [userId, update, requestSync],
  );

  // A unit opens on the server by itself: its lessons, homework and tests are
  // fetched when the time comes, on a page left open too.
  const nextOpening = (loaded?.userId === userId ? (loaded?.classrooms ?? []) : [])
    .flatMap((room) => (room.next_opening_at ? [Date.parse(room.next_opening_at)] : []))
    .reduce((earliest, at) => Math.min(earliest, at), Infinity);
  useEffect(() => {
    if (!isOnline || nextOpening === Infinity) return;
    // Spread out a little, so a whole class does not ask in the same moment.
    const wait = nextOpening - Date.now() + 1_000 + Math.random() * 4_000;
    const timer = setTimeout(
      () => void (autoAllowed ? syncNow() : fetchClasses()),
      Math.min(wait > 0 ? wait : ASK_AGAIN, LONGEST_WAIT),
    );
    return () => clearTimeout(timer);
  }, [loaded, nextOpening, isOnline, autoAllowed, syncNow, fetchClasses]);

  const value = useMemo<FocusValue>(() => {
    const mine = loaded?.userId === userId ? loaded : null;
    const classrooms = mine?.classrooms ?? null;
    return {
      classrooms,
      focused: classrooms ? focusedClass(classrooms, mine!.choice) : mine?.settled ? null : undefined,
      setFocus,
      refresh: fetchClasses,
    };
  }, [loaded, userId, setFocus, fetchClasses]);

  return <FocusContext.Provider value={value}>{children}</FocusContext.Provider>;
}

export function useFocus(): FocusValue {
  const value = useContext(FocusContext);
  if (!value) throw new Error('useFocus must be used inside a FocusProvider');
  return value;
}
