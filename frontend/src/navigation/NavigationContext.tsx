import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { BackHandler, Platform } from 'react-native';

import { INITIAL_ROUTE, isRouteName, type RouteName, type RouteParamList } from './routes';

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

type NavigationValue = {
  route: Route;
  stack: Route[];
  canGoBack: boolean;
  navigate: <T extends RouteName>(name: T, params?: RouteParamList[T]) => void;
  replace: <T extends RouteName>(name: T, params?: RouteParamList[T]) => void;
  goBack: () => void;
  reset: (name: RouteName) => void;
};

const NavigationContext = createContext<NavigationValue | null>(null);

const isWeb = Platform.OS === 'web';

function readRouteFromHash(): RouteName | null {
  if (!isWeb || typeof window === 'undefined') return null;
  const name = window.location.hash.replace(/^#\/?/, '').split('?')[0];
  return isRouteName(name) ? name : null;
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
  const [stack, setStack] = useState<Route[]>(() => [{ name: readRouteFromHash() ?? INITIAL_ROUTE }]);
  const route = stack[stack.length - 1];

  const navigate = useCallback<NavigationValue['navigate']>((name, params) => {
    setStack((current) => {
      const top = current[current.length - 1];
      if (top.name === name && params === undefined) return current;
      return [...current, { name, params }];
    });
    writeRouteToHash(name, 'push');
  }, []);

  const replace = useCallback<NavigationValue['replace']>((name, params) => {
    setStack((current) => [...current.slice(0, -1), { name, params }]);
    writeRouteToHash(name, 'replace');
  }, []);

  const goBack = useCallback(() => {
    setStack((current) => {
      if (current.length < 2) return current;
      const next = current.slice(0, -1);
      writeRouteToHash(next[next.length - 1].name, 'replace');
      return next;
    });
  }, []);

  const reset = useCallback((name: RouteName) => {
    setStack([{ name }]);
    writeRouteToHash(name, 'replace');
  }, []);

  // Keep the initial URL in sync (e.g. someone opened "/" with no hash).
  useEffect(() => {
    writeRouteToHash(route.name, 'replace');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Browser back/forward buttons.
  useEffect(() => {
    if (!isWeb || typeof window === 'undefined') return;
    const onPopState = () => {
      const name = readRouteFromHash() ?? INITIAL_ROUTE;
      setStack((current) => {
        if (current[current.length - 1].name === name) return current;
        const existingIndex = current.findIndex((entry) => entry.name === name);
        return existingIndex >= 0 ? current.slice(0, existingIndex + 1) : [...current, { name }];
      });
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
    () => ({ route, stack, canGoBack: stack.length > 1, navigate, replace, goBack, reset }),
    [route, stack, navigate, replace, goBack, reset],
  );

  return <NavigationContext.Provider value={value}>{children}</NavigationContext.Provider>;
}

export function useNavigation(): NavigationValue {
  const value = useContext(NavigationContext);
  if (!value) throw new Error('useNavigation must be used inside a NavigationProvider');
  return value;
}

export function useRoute<T extends RouteName>(): Route<T> {
  return useNavigation().route as Route<T>;
}
