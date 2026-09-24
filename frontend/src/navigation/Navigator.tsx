import React, { useEffect } from 'react';

import { useAuth } from '../context/AuthContext';
import { useNavigation } from './NavigationContext';
import { ROUTES } from './routes';

/** Renders the active route and enforces its auth and role requirements. */
export default function Navigator() {
  const { route, replace } = useNavigation();
  const { user, isAuthenticated, isRestoring } = useAuth();

  const definition = ROUTES[route.name];
  const settled = !isRestoring;

  const needsLogin = Boolean(definition.requiresAuth) && !isAuthenticated && settled;
  const wrongRole =
    settled &&
    definition.roles !== undefined &&
    (user === null || !definition.roles.includes(user.role));

  useEffect(() => {
    if (needsLogin) replace('login', { redirectTo: route.name });
    // A signed-in user without the role has nowhere useful to go but home.
    else if (wrongRole) replace('home');
  }, [needsLogin, wrongRole, replace, route.name]);

  if (needsLogin || wrongRole) return null;

  const Screen = definition.component;
  return <Screen {...(route.params ?? {})} />;
}
