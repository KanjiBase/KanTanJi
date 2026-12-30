import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { BackHandler, Platform } from 'react-native';

import ConfirmDialog from '../components/ConfirmDialog';
import { useI18n } from '../i18n';
import { INITIAL_ROUTE, routeNamed, type RouteName, type RouteParamList } from './routes';

/**
 * A deliberately small stack navigator that works identically on web and
 * native, with no extra dependencies. On the web it keeps the URL hash in sync
 * so browser back/forward and bookmarks behave as users expect.
 *
 * If the project later outgrows this, the public surface (`useNavigation`,
 * `useRoute`) matches what a React Navigation / Expo Router migration exposes.
 */

export type Route<T extends RouteName = RouteName> = {
  name: T;
  params?: RouteParamList[T];
};

/** Leave even if the page has unsaved changes: the question was asked already. */
type Force = { force?: boolean };

type NavigationValue = {
  route: Route;
  stack: Route[];
  canGoBack: boolean;
  /** Asks first while the page has unsaved changes (see `useUnsavedChanges`). */
  navigate: <T extends RouteName>(name: T, params?: RouteParamList[T], options?: Force) => void;
  /**
   * Never asks: it is how the app redirects (to sign in, home when offline),
   * not something the learner chose.
   */
  replace: <T extends RouteName>(name: T, params?: RouteParamList[T]) => void;
  /** Asks first, like `navigate`. */
  goBack: () => void;
  /** Asks first, like `navigate`. */
  reset: (name: RouteName, options?: Force) => void;
  /** Whether the page on screen has changes that leaving would lose. */
  hasUnsavedChanges: boolean;
  /**
   * Run something that throws the page's unsaved changes away (Start new,
   * Discard), asking first if there are any.
   */
  confirmLeave: (action: () => void) => void;
  /** For `useUnsavedChanges`: one page's say on whether it has unsaved changes. */
  reportUnsaved: (id: symbol, dirty: boolean) => void;
};

const NavigationContext = createContext<NavigationValue | null>(null);

const isWeb = Platform.OS === 'web';

function readRouteFromHash(): Route | null {
  if (!isWeb || typeof window === 'undefined') return null;
  return routeNamed(window.location.hash.replace(/^#\/?/, '').split('?')[0]) as Route | null;
}

function writeRouteToHash(name: RouteName, mode: 'push' | 'replace'): void {
  if (!isWeb || typeof window === 'undefined') return;
  const hash = `#/${name}`;
  if (window.location.hash === hash) return;
  const url = `${window.location.pathname}${window.location.search}${hash}`;
  if (mode === 'replace') window.history.replaceState(null, '', url);
  else window.history.pushState(null, '', url);
}

export function NavigationProvider({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const [stack, setStack] = useState<Route[]>(() => [readRouteFromHash() ?? { name: INITIAL_ROUTE }]);
  const route = stack[stack.length - 1];
  const stackRef = useRef(stack);
  stackRef.current = stack;

  // --- unsaved changes --------------------------------------------------
  //-- The pages that have unsaved changes right now (usually one), and what
  //-- waits on "leave anyway?".
  const unsaved = useRef(new Set<symbol>());
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);
  const [pending, setPending] = useState<(() => void) | null>(null);

  const reportUnsaved = useCallback((id: symbol, dirty: boolean) => {
    if (dirty) unsaved.current.add(id);
    else unsaved.current.delete(id);
    setHasUnsavedChanges(unsaved.current.size > 0);
  }, []);

  /** Run `action` now, or once the learner agrees to lose their changes. */
  const confirmLeave = useCallback((action: () => void) => {
    if (unsaved.current.size === 0) action();
    else setPending(() => action);
  }, []);

  // Closing the tab or reloading: the browser asks, in its own words.
  useEffect(() => {
    if (!isWeb || typeof window === 'undefined' || !hasUnsavedChanges) return;
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [hasUnsavedChanges]);

  // --- moving ------------------------------------------------------------
  const go = useCallback((name: RouteName, params?: unknown) => {
    setStack((current) => {
      const top = current[current.length - 1];
      // Already here, as asked. (From one deck's editor to the list of decks
      // is the same route without params, and is a move.)
      if (top.name === name && params === undefined && top.params === undefined) return current;
      return [...current, { name, params } as Route];
    });
    writeRouteToHash(name, 'push');
  }, []);

  const navigate = useCallback<NavigationValue['navigate']>(
    (name, params, options) => {
      if (options?.force) go(name, params);
      else confirmLeave(() => go(name, params));
    },
    [go, confirmLeave],
  );

  const replace = useCallback<NavigationValue['replace']>((name, params) => {
    setStack((current) => [...current.slice(0, -1), { name, params }]);
    writeRouteToHash(name, 'replace');
  }, []);

  const goBack = useCallback(() => {
    if (stackRef.current.length < 2) return;
    confirmLeave(() =>
      setStack((current) => {
        if (current.length < 2) return current;
        const next = current.slice(0, -1);
        writeRouteToHash(next[next.length - 1].name, 'replace');
        return next;
      }),
    );
  }, [confirmLeave]);

  const reset = useCallback<NavigationValue['reset']>(
    (name, options) => {
      const action = () => {
        setStack([{ name }]);
        writeRouteToHash(name, 'replace');
      };
      if (options?.force) action();
      else confirmLeave(action);
    },
    [confirmLeave],
  );

  // Keep the initial URL in sync (e.g. someone opened "/" with no hash).
  useEffect(() => {
    writeRouteToHash(route.name, 'replace');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Browser back/forward buttons.
  useEffect(() => {
    if (!isWeb || typeof window === 'undefined') return;
    const onPopState = () => {
      const target = readRouteFromHash() ?? { name: INITIAL_ROUTE };
      const { name } = target;
      const top = stackRef.current[stackRef.current.length - 1];
      if (top.name === name) return;
      const move = () => {
        setStack((current) => {
          if (current[current.length - 1].name === name) return current;
          const existingIndex = current.findIndex((entry) => entry.name === name);
          return existingIndex >= 0 ? current.slice(0, existingIndex + 1) : [...current, target];
        });
        writeRouteToHash(name, 'replace');
      };
      if (unsaved.current.size === 0) {
        move();
        return;
      }
      // The browser has already moved: put this page's address back, and
      // move only if the learner agrees to lose their changes.
      writeRouteToHash(top.name, 'push');
      setPending(() => move);
    };
    window.addEventListener('popstate', onPopState);
    window.addEventListener('hashchange', onPopState);
    return () => {
      window.removeEventListener('popstate', onPopState);
      window.removeEventListener('hashchange', onPopState);
    };
  }, []);

  // Android hardware back button.
  useEffect(() => {
    if (Platform.OS !== 'android') return;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
      if (stack.length < 2) return false;
      goBack();
      return true;
    });
    return () => subscription.remove();
  }, [goBack, stack.length]);

  const value = useMemo<NavigationValue>(
    () => ({
      route,
      stack,
      canGoBack: stack.length > 1,
      navigate,
      replace,
      goBack,
      reset,
      hasUnsavedChanges,
      confirmLeave,
      reportUnsaved,
    }),
    [route, stack, navigate, replace, goBack, reset, hasUnsavedChanges, confirmLeave, reportUnsaved],
  );

  return (
    <NavigationContext.Provider value={value}>
      {children}
      <ConfirmDialog
        visible={pending !== null}
        title={t('unsaved.title')}
        message={t('unsaved.body')}
        confirmLabel={t('unsaved.leave')}
        cancelLabel={t('unsaved.stay')}
        destructive
        onCancel={() => setPending(null)}
        onConfirm={() => {
          const action = pending;
          setPending(null);
          action?.();
        }}
      />
    </NavigationContext.Provider>
  );
}

/**
 * Says whether this page has changes that leaving it would lose. While it
 * does, leaving it (the menu, a link, the browser's back button) and the
 * page's own `confirmLeave` actions ask first, and closing the tab makes the
 * browser ask.
 */
export function useUnsavedChanges(dirty: boolean): void {
  const { reportUnsaved } = useNavigation();
  const id = useRef(Symbol('unsaved')).current;
  useEffect(() => {
    reportUnsaved(id, dirty);
  }, [id, dirty, reportUnsaved]);
  // A page that is gone has nothing left to lose.
  useEffect(() => () => reportUnsaved(id, false), [id, reportUnsaved]);
}

export function useNavigation(): NavigationValue {
  const value = useContext(NavigationContext);
  if (!value) throw new Error('useNavigation must be used inside a NavigationProvider');
  return value;
}

export function useRoute<T extends RouteName>(): Route<T> {
  return useNavigation().route as Route<T>;
}
