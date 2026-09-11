import type { ComponentType } from 'react';

import DeckBuilderScreen from '../screens/DeckBuilderScreen';
import GardenScreen from '../screens/GardenScreen';
import HomeScreen from '../screens/HomeScreen';
import LoginScreen from '../screens/LoginScreen';
import QuizScreen from '../screens/QuizScreen';
import ReaderScreen from '../screens/ReaderScreen';

/**
 * Route table. Adding a screen = adding one entry here plus the component;
 * nothing else in the navigation layer needs to change.
 */
export type RouteParamList = {
  home: undefined;
  login: { redirectTo?: RouteName } | undefined;
  quiz: { deckId?: string; mode?: string } | undefined;
  reader: undefined;
  decks: { editDeckId?: string } | undefined;
  garden: undefined;
};

export type RouteName = keyof RouteParamList;

export type RouteDefinition = {
  component: ComponentType<any>;
  /** Shown in the header navigation; omit to keep the route out of the menu. */
  title?: string;
  /** Redirects to the login screen when nobody is signed in. */
  requiresAuth?: boolean;
};

export const ROUTES: Record<RouteName, RouteDefinition> = {
  home: { component: HomeScreen, title: 'Home' },
  quiz: { component: QuizScreen, title: 'Practice' },
  reader: { component: ReaderScreen, title: 'Reader' },
  decks: { component: DeckBuilderScreen, title: 'Decks', requiresAuth: true },
  garden: { component: GardenScreen, title: 'Garden', requiresAuth: true },
  login: { component: LoginScreen },
};

export const INITIAL_ROUTE: RouteName = 'home';

export const MENU_ROUTES = (Object.keys(ROUTES) as RouteName[]).filter(
  (name) => ROUTES[name].title !== undefined,
);

export function isRouteName(value: string): value is RouteName {
  return Object.prototype.hasOwnProperty.call(ROUTES, value);
}
