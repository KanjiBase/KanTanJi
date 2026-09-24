import type { ComponentType } from 'react';

import type { TranslationKey } from '../i18n';
import type { UserRole } from '../types';
import ClassesScreen from '../screens/ClassesScreen';
import ClassroomScreen from '../screens/ClassroomScreen';
import DeckBuilderScreen from '../screens/DeckBuilderScreen';
import GardenScreen from '../screens/GardenScreen';
import HomeScreen from '../screens/HomeScreen';
import HomeworkScreen from '../screens/HomeworkScreen';
import LoginScreen from '../screens/LoginScreen';
import QuizScreen from '../screens/QuizScreen';
import ReaderScreen from '../screens/ReaderScreen';
import SettingsScreen from '../screens/SettingsScreen';
import TestBuilderScreen from '../screens/TestBuilderScreen';

/**
 * Route table. Adding a screen = adding one entry here plus the component;
 * nothing else in the navigation layer needs to change.
 */
export type RouteParamList = {
  home: undefined;
  login: { redirectTo?: RouteName } | undefined;
  quiz: { deckId?: string; mode?: string; sessionId?: string; assignmentId?: string } | undefined;
  reader: undefined;
  decks: { editDeckId?: string } | undefined;
  garden: undefined;
  classes: undefined;
  classroom: { classroomId?: string } | undefined;
  tests: { classroomId?: string; editTestId?: string } | undefined;
  homework: undefined;
  settings: undefined;
};

export type RouteName = keyof RouteParamList;

export type RouteDefinition = {
  component: ComponentType<any>;
  /** Shown in the header navigation; omit to keep the route out of the menu. */
  titleKey?: TranslationKey;
  /** Redirects to the login screen when nobody is signed in. */
  requiresAuth?: boolean;
  /** Restricts the route (and its menu entry) to these roles. */
  roles?: UserRole[];
};

export const ROUTES: Record<RouteName, RouteDefinition> = {
  home: { component: HomeScreen, titleKey: 'nav.home' },
  quiz: { component: QuizScreen, titleKey: 'nav.quiz' },
  reader: { component: ReaderScreen, titleKey: 'nav.reader' },
  decks: { component: DeckBuilderScreen, titleKey: 'nav.decks', requiresAuth: true },
  classes: { component: ClassesScreen, titleKey: 'nav.classes', requiresAuth: true },
  homework: { component: HomeworkScreen, titleKey: 'nav.homework', requiresAuth: true },
  garden: { component: GardenScreen, titleKey: 'nav.garden', requiresAuth: true },
  settings: { component: SettingsScreen, titleKey: 'nav.settings' },
  tests: {
    component: TestBuilderScreen,
    titleKey: 'tests.title',
    requiresAuth: true,
    roles: ['teacher', 'admin'],
  },
  // Reached from within the class list rather than from the menu.
  classroom: { component: ClassroomScreen, requiresAuth: true },
  login: { component: LoginScreen },
};

export const INITIAL_ROUTE: RouteName = 'home';

const MENU_ORDER: RouteName[] = [
  'home',
  'quiz',
  'reader',
  'decks',
  'classes',
  // Teachers only — `roles` on the route filters it out for everyone else.
  'tests',
  'homework',
  'garden',
  'settings',
];

/** Menu entries this user is allowed to see. */
export function menuRoutes(role: UserRole | null): RouteName[] {
  return MENU_ORDER.filter((name) => {
    const definition = ROUTES[name];
    if (!definition.titleKey) return false;
    if (!definition.roles) return true;
    return role !== null && definition.roles.includes(role);
  });
}

export function isRouteName(value: string): value is RouteName {
  return Object.prototype.hasOwnProperty.call(ROUTES, value);
}
