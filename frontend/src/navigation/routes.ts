import type { ComponentType } from 'react';

import type { ExerciseOptions } from '../exercises/base';
import type { TranslationKey } from '../i18n';
import type { UserRole } from '../types';
import CardCollectionScreen from '../screens/CardCollectionScreen';
import ClassesScreen from '../screens/ClassesScreen';
import ClassroomScreen from '../screens/ClassroomScreen';
import DeckBuilderScreen from '../screens/DeckBuilderScreen';
import DeckEditorScreen from '../screens/DeckEditorScreen';
import DeckImportScreen from '../screens/DeckImportScreen';
import DeckLibraryScreen from '../screens/DeckLibraryScreen';
import GardenScreen from '../screens/GardenScreen';
import HomeScreen from '../screens/HomeScreen';
import HomeworkEditorScreen from '../screens/HomeworkEditorScreen';
import HomeworkScreen from '../screens/HomeworkScreen';
import LoginScreen from '../screens/LoginScreen';
import QuizScreen from '../screens/QuizScreen';
import ReaderScreen from '../screens/ReaderScreen';
import ResultsScreen from '../screens/ResultsScreen';
import SettingsScreen from '../screens/SettingsScreen';
import StatsScreen from '../screens/StatsScreen';
import TestEditorScreen from '../screens/TestEditorScreen';

/**
 * Route table. Adding a screen = adding one entry here plus the component;
 * nothing else in the navigation layer needs to change.
 */
export type RouteParamList = {
  home: undefined;
  login: { redirectTo?: RouteName } | undefined;
  /** The deck list: where practice is started from. */
  decks: undefined;
  quiz:
    | {
        deckId?: string;
        mode?: string;
        sessionId?: string;
        assignmentId?: string;
        questionCount?: number;
        /** Course decks: only these lessons (missing = all). */
        lessonKeys?: string[];
        /** Only words up to this importance level (missing = all). */
        maxLevel?: number;
        /** Only words with one of these tags (missing = any word). */
        labels?: string[];
        /** The exercise's switches that are on. */
        options?: ExerciseOptions;
        /** The language meanings are shown in (missing = the one chosen in Settings). */
        meaningLanguage?: string;
      }
    | undefined;
  reader: undefined;
  builder: { editDeckId?: string } | undefined;
  /** The deck editor: one of your imported decks; without `deckId`, it asks which. */
  deckEditor: { deckId?: string } | undefined;
  import: undefined;
  garden: undefined;
  /** The card collection: every kanji card, which you have, combining them. */
  cards: undefined;
  classes: undefined;
  classroom: { classroomId?: string } | undefined;
  /**
   * The test editor. With no `testId` it creates; `templateId` prefills a copy,
   * and `classroomId` preselects the class you came from.
   */
  testEditor: { testId?: string; templateId?: string; classroomId?: string } | undefined;
  /** The homework editor: `assignmentId` edits, and `classroomId` preselects a class. */
  homeworkEditor: { assignmentId?: string; classroomId?: string } | undefined;
  /** Homework and tests, on two tabs — for students and teachers alike. */
  homework: { tab?: 'homework' | 'tests' } | undefined;
  /**
   * Your answers to a test you handed in: `testId` for one sat from the Tests
   * tab, `assignmentId` for homework that sets one.
   */
  results: { testId?: string; assignmentId?: string } | undefined;
  /**
   * Statistics. No params: your own (*My progress*). `classroomId`: a class,
   * for its teacher, and with `studentId` one student of it. `testId`: a
   * test's question analysis, for its author.
   */
  stats: { classroomId?: string; studentId?: string; testId?: string } | undefined;
  settings: undefined;
};

export type RouteName = keyof RouteParamList;

export type RouteDefinition = {
  component: ComponentType<any>;
  /** Redirects to the login screen when nobody is signed in. */
  requiresAuth?: boolean;
  /** Restricts the route (and its menu entry) to these roles. */
  roles?: UserRole[];
  /**
   * Needs the backend. The learner's side of the app is offline-first — decks,
   * practice, homework, the garden and the Reader all work from the device —
   * so this is left on the screens that edit shared server state as you go:
   * the deck builder, imports, classes and the teacher's tests.
   *
   * A function decides by the route's params, for a route that is several
   * pages; it is called without params for the menu entry. Ask through
   * `needsConnection`, which handles both forms.
   */
  requiresOnline?: boolean | ((params: any) => boolean);
};

export const ROUTES: Record<RouteName, RouteDefinition> = {
  // Offline-first: these all work from what is on the device.
  home: { component: HomeScreen },
  decks: { component: DeckLibraryScreen },
  reader: { component: ReaderScreen },
  settings: { component: SettingsScreen },
  quiz: { component: QuizScreen },

  builder: { component: DeckBuilderScreen, requiresAuth: true, requiresOnline: true },
  deckEditor: { component: DeckEditorScreen, requiresAuth: true, requiresOnline: true },
  import: { component: DeckImportScreen, requiresAuth: true, requiresOnline: true },
  classes: { component: ClassesScreen, requiresAuth: true, requiresOnline: true },
  homework: { component: HomeworkScreen, requiresAuth: true },
  garden: { component: GardenScreen, requiresAuth: true },
  // Rolled and combined on the server.
  // Offline it shows the copy the last sync kept; combining and chests wait for a connection.
  cards: { component: CardCollectionScreen, requiresAuth: true },
  // Worked out on the server from every graded answer. Your own (no params)
  // opens offline on the copy the last sync saved; a class's, a student's and
  // a test's need the server.
  stats: {
    component: StatsScreen,
    requiresAuth: true,
    requiresOnline: (params?: RouteParamList['stats']) => Boolean(params?.classroomId || params?.testId),
  },
  classroom: { component: ClassroomScreen, requiresAuth: true, requiresOnline: true },
  // The editors are reached from the Homework page rather than the menu: you
  // always arrive knowing whether you are creating or editing.
  homeworkEditor: {
    component: HomeworkEditorScreen,
    requiresAuth: true,
    requiresOnline: true,
    roles: ['teacher', 'admin'],
  },
  // Your handed-in papers, kept on the server; opened from the Homework page.
  results: { component: ResultsScreen, requiresAuth: true, requiresOnline: true },
  testEditor: {
    component: TestEditorScreen,
    requiresAuth: true,
    requiresOnline: true,
    roles: ['teacher', 'admin'],
  },
  login: { component: LoginScreen, requiresOnline: true },
};

export const INITIAL_ROUTE: RouteName = 'home';

/** Whether this page needs the backend; without params, whether its menu entry does. */
export function needsConnection(name: RouteName, params?: unknown): boolean {
  const rule = ROUTES[name].requiresOnline;
  return typeof rule === 'function' ? rule(params) : Boolean(rule);
}

export type MenuItem = {
  route: RouteName;
  labelKey: TranslationKey;
};

export type MenuGroup = {
  titleKey: TranslationKey;
  items: MenuItem[];
};

/**
 * The sidebar, and the whole of it: a route not listed here has no menu entry.
 *
 * Labels live with the menu rather than on the route, so "is it in the menu" and
 * "what is it called" are one decision instead of two that can disagree. The
 * routes deliberately missing are `quiz` (reached by choosing a deck, so you
 * always know what you are about to practise), `classroom` (opened from the
 * class list), the two editors (opened from the Homework page) and `login`.
 *
 * Grouping is for legibility: a teacher has ten entries, and four short lists
 * scan far better than one long one.
 */
const MENU_GROUPS: MenuGroup[] = [
  {
    titleKey: 'nav.groupLearn',
    items: [
      { route: 'home', labelKey: 'nav.home' },
      { route: 'decks', labelKey: 'nav.decks' },
      // { route: 'reader', labelKey: 'nav.reader' },
      { route: 'stats', labelKey: 'nav.stats' },
    ],
  },
  {
    titleKey: 'nav.groupCreate',
    items: [
      // One entry for your decks: the list of them, editing, and New deck,
      // which opens the page that puts a deck together from others.
      { route: 'deckEditor', labelKey: 'nav.deckEditor' },
      { route: 'import', labelKey: 'nav.import' },
    ],
  },
  {
    titleKey: 'nav.groupClass',
    items: [
      { route: 'classes', labelKey: 'nav.classes' },
      // Homework and tests share one page, on two tabs.
      { route: 'homework', labelKey: 'nav.homework' },
    ],
  },
  {
    titleKey: 'nav.groupMore',
    items: [
      { route: 'garden', labelKey: 'nav.garden' },
      { route: 'cards', labelKey: 'nav.cards' },
      { route: 'settings', labelKey: 'nav.settings' },
    ],
  },
];

/** The menu this user is allowed to see, with empty groups dropped. */
export function menuGroups(role: UserRole | null): MenuGroup[] {
  return MENU_GROUPS.map((group) => ({
    titleKey: group.titleKey,
    items: group.items.filter((item) => {
      const { roles } = ROUTES[item.route];
      return roles === undefined || (role !== null && roles.includes(role));
    }),
  })).filter((group) => group.items.length > 0);
}

/**
 * The menu entry a page belongs under, for the sidebar's highlight. Most pages
 * are their own entry; a class's page and its statistics sit under Classes,
 * and the editors and a test's question analysis under Homework — rather than
 * lighting up *My progress* while a teacher looks at a class.
 */
export function menuRouteOf(name: RouteName, params?: unknown): RouteName {
  const p = (params ?? {}) as { classroomId?: string; testId?: string };
  if (name === 'stats') return p.testId ? 'homework' : p.classroomId ? 'classes' : 'stats';
  if (name === 'classroom') return 'classes';
  if (name === 'homeworkEditor' || name === 'testEditor' || name === 'results') return 'homework';
  // New deck (and editing a deck built from others) lives under the deck builder.
  if (name === 'builder') return 'deckEditor';
  return name;
}

export function isRouteName(value: string): value is RouteName {
  return Object.prototype.hasOwnProperty.call(ROUTES, value);
}
