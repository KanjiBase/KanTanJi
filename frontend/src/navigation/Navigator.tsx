import React, { useEffect } from 'react';

import { useAuth } from '../context/AuthContext';
import { useNavigation } from './NavigationContext';
import { ROUTES } from './routes';

/** Renders the active route and enforces per-route auth requirements. */
export default function Navigator() {
  const { route, replace } = useNavigation();
  const { isAuthenticated, isRestoring } = useAuth();

  const definition = ROUTES[route.name];
  const mustRedirect = Boolean(definition.requiresAuth) && !isAuthenticated && !isRestoring;

  useEffect(() => {
    if (mustRedirect) replace('login', { redirectTo: route.name });
  }, [mustRedirect, replace, route.name]);

  if (mustRedirect) return null;

  const Screen = definition.component;
  return <Screen {...(route.params ?? {})} />;
}
