import React, { useEffect } from 'react';

import { useAuth } from '../context/AuthContext';
import { useNetwork } from '../context/NetworkContext';
import { useNavigation } from './NavigationContext';
import { needsConnection, ROUTES } from './routes';

/** Renders the active route and enforces its auth, role and network needs. */
export default function Navigator() {
  const { route, replace } = useNavigation();
  const { user, isAuthenticated, isRestoring } = useAuth();
  const { isOnline } = useNetwork();

  const definition = ROUTES[route.name];
  const settled = !isRestoring;

  const needsLogin = Boolean(definition.requiresAuth) && !isAuthenticated && settled;
  const wrongRole =
    settled &&
    definition.roles !== undefined &&
    (user === null || !definition.roles.includes(user.role));
  const needsNetwork = needsConnection(route.name, route.params) && !isOnline;

  useEffect(() => {
    if (needsLogin) replace('login', { redirectTo: route.name });
    // A signed-in user without the role has nowhere useful to go but home.
    else if (wrongRole) replace('home');
    // Offline, home still works and explains what is unavailable.
    else if (needsNetwork) replace('home');
  }, [needsLogin, wrongRole, needsNetwork, replace, route.name]);

  if (needsLogin || wrongRole || needsNetwork) return null;
  // A page that needs an account waits for the saved session: rendered before
  // it is restored, its first requests would go out without the token and it
  // would show what a signed-out visitor sees (the builder, reloaded, offered
  // only the public courses).
  if (definition.requiresAuth && !isAuthenticated && !settled) return null;

  const Screen = definition.component;
  return <Screen {...(route.params ?? {})} />;
}
