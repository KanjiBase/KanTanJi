import type { WordChoice } from '../offline/generators';
import type { ComponentType } from 'react';

import type { ExerciseOptions } from '../exercises/base';
import type { TranslationKey } from '../i18n';
import type { CardSet } from '../hooks/useCardSession';
import type { PracticeSet } from '../lib/practiceSet';
import type { PracticeSetup } from '../lib/preferences';
import type { UserRole } from '../types';
import AddWordScreen from '../screens/AddWordScreen';
import AnkiImportScreen from '../screens/AnkiImportScreen';
import CardCollectionScreen from '../screens/CardCollectionScreen';
import KarutaScreen from '../screens/KarutaScreen';
import ClassesScreen from '../screens/ClassesScreen';
import DeckBuilderScreen from '../screens/DeckBuilderScreen';
import DeckEditorScreen from '../screens/DeckEditorScreen';
import DeckScreen from '../screens/DeckScreen';
import DeckImportScreen from '../screens/DeckImportScreen';
import GamesScreen from '../screens/GamesScreen';
import GardenScreen from '../screens/GardenScreen';
import HomeScreen from '../screens/HomeScreen';
import LoginScreen from '../screens/LoginScreen';
import MyDecksScreen from '../screens/MyDecksScreen';
import PractiseScreen from '../screens/PractiseScreen';
import QuizScreen from '../screens/QuizScreen';
import ReaderScreen from '../screens/ReaderScreen';
import ResultsScreen from '../screens/ResultsScreen';
import ReviewScreen from '../screens/ReviewScreen';
import SettingsScreen from '../screens/SettingsScreen';
import StatsScreen from '../screens/StatsScreen';
import { HomeworkEditorScreen, TestEditorScreen } from '../screens/WorkEditorScreen';

/** The tabs of the Classes page. */
export type ClassTab = 'plan' | 'work' | 'files' | 'students' | 'progress' | 'settings';

/**
 * Route table. Adding a screen = adding one entry here plus the component;
 * nothing else in the navigation layer needs to change.
 */
export type RouteParamList = {
  home: undefined;
  login: { redirectTo?: RouteName } | undefined;
  /** Practise: today's flash cards, and any other practice. */
  decks: undefined;
  /** Your decks: the learning order, your own, and the shared ones by where they come from. */
  myDecks: undefined;
  quiz:
    | {
        deckId?: string;
        mode?: string;
        /** A set the app picks out of any deck, instead of `deckId`; `items` names what is asked. */
        set?: PracticeSet;
        size?: number;
        items?: string[];
        /** A practice put together by hand (`lib/practicePlan.ts`), instead of all below. */
        plan?: PracticeSetup;
        sessionId?: string;
        assignmentId?: string;
        /** The part of the homework. */
        stepId?: string;
        questionCount?: number;
        /** Course decks: only these lessons (missing = all). */
        lessonKeys?: string[];
        /** Only words up to this importance level (missing = all). */
        maxLevel?: number;
        /** Only words with one of these tags (missing = any word). */
        labels?: string[];
        /** Which words besides, as a step of a class chooses them. */
        words?: WordChoice;
        /** The exercise's switches that are on. */
        options?: ExerciseOptions;
        /** The language meanings are shown in (missing = the one chosen in Settings). */
        meaningLanguage?: string;
      }
    | undefined;
  /** Flash cards: today's set, unless told another one. */
  review: CardSet | undefined;
  /** With a text it shows that one, such as a reading of a class. */
  reader: { title: string; text: string } | undefined;
  builder: { editDeckId?: string } | undefined;
  /** The deck editor: one of your imported decks; without `deckId`, your decks to pick it from. */
  deckEditor: { deckId?: string } | undefined;
  /** A deck to look at, or one lesson of it; without `deckId`, your decks to pick it from. */
  deck: { deckId?: string; lesson?: string | null } | undefined;
  import: undefined;
  /** Decks and progress from Anki. */
  ankiImport: undefined;
  /** Add a word met somewhere else to a deck of your own. */
  addWord: undefined;
  garden: undefined;
  /** The card collection: every kanji card, which you have, combining them. */
  cards: undefined;
  /** Karuta with your own cards. */
  karuta: undefined;
  /**
   * Your classes: the plan, homework and tests, settings and, for the teacher,
   * the students and their progress. It opens on the class that was entered (`FocusContext`);
   * `all` shows every class instead, to enter another.
   */
  classes: { tab?: ClassTab; all?: boolean } | undefined;
  /**
   * The test editor. With no `testId` it creates; `templateId` prefills a copy,
   * and `classroomId` preselects the class you came from. `unitId`: the unit of
   * that class a new test goes into.
   */
  testEditor: { testId?: string; templateId?: string; classroomId?: string; unitId?: string } | undefined;
  /** The homework editor: `assignmentId` edits, and `classroomId` preselects a class, `unitId` a unit of it for new homework; `start` is a kind of step to begin with. */
  homeworkEditor: { assignmentId?: string; classroomId?: string; unitId?: string; start?: string } | undefined;
  /**
   * Your answers to a test you handed in: `testId` for one sat from the Tests
   * tab, `assignmentId` and `partId` for one that is a part of homework.
   */
  results: { testId?: string; assignmentId?: string; partId?: string } | undefined;
  /**
   * Statistics. No params: your own (*My progress*). `studentId`: one student
   * of a class, for its teacher. `testId`: a test's question analysis, for its
   * author.
   */
  stats: { classroomId: string; studentId: string } | { testId: string } | undefined;
  /** `connect`: the code an outside app shows, to connect it (a link from the app opens it so). */
  settings: { connect?: string } | undefined;
  /** Games that play with your words, and how to get them. */
  games: undefined;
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
   * the deck builder, imports and the teacher's editors. The Classes page opens
   * offline too; the parts of it that need the server say so.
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
  decks: { component: PractiseScreen },
  myDecks: { component: MyDecksScreen },
  reader: { component: ReaderScreen },
  settings: { component: SettingsScreen },
  quiz: { component: QuizScreen },
  review: { component: ReviewScreen },

  builder: { component: DeckBuilderScreen, requiresAuth: true, requiresOnline: true },
  deckEditor: { component: DeckEditorScreen, requiresAuth: true, requiresOnline: true },
  deck: { component: DeckScreen },
  import: { component: DeckImportScreen, requiresAuth: true, requiresOnline: true },
  ankiImport: { component: AnkiImportScreen, requiresAuth: true, requiresOnline: true },
  // Queued like practice; without a connection it knows only the downloaded decks.
  addWord: { component: AddWordScreen, requiresAuth: true },
  classes: { component: ClassesScreen, requiresAuth: true },
  garden: { component: GardenScreen, requiresAuth: true },
  // Rolled and combined on the server.
  // Offline it shows the copy the last sync kept; combining and chests wait for a connection.
  cards: { component: CardCollectionScreen, requiresAuth: true },
  // A round is paid by the server when it ends.
  karuta: { component: KarutaScreen, requiresAuth: true, requiresOnline: true },
  // Opens offline; the buttons that need the server say so.
  games: { component: GamesScreen, requiresAuth: true },
  // Worked out on the server from every graded answer. Your own (no params)
  // opens offline on the copy the last sync saved; a student's and a test's
  // need the server.
  stats: {
    component: StatsScreen,
    requiresAuth: true,
    requiresOnline: (params?: RouteParamList['stats']) => params !== undefined,
  },
  // The editors are reached from the Classes page rather than the menu: you
  // always arrive knowing whether you are creating or editing.
  homeworkEditor: {
    component: HomeworkEditorScreen,
    requiresAuth: true,
    requiresOnline: true,
    roles: ['teacher', 'admin'],
  },
  // Your handed-in papers, kept on the server; opened from the Classes page.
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
 * routes deliberately missing are `quiz` and `review` (reached from Practise, so
 * you always know what you are about to practise), everything that adds or
 * changes a deck (on Decks), the two editors (opened from the Classes page) and
 * `login`.
 *
 * Grouping is for legibility: a few short lists scan far better than one long one.
 */
const MENU_GROUPS: MenuGroup[] = [
  {
    titleKey: 'nav.groupLearn',
    items: [
      { route: 'home', labelKey: 'nav.home' },
      { route: 'decks', labelKey: 'nav.decks' },
      // Adding, building and importing are on that page.
      { route: 'myDecks', labelKey: 'nav.myDecks' },
      // { route: 'reader', labelKey: 'nav.reader' },
      { route: 'stats', labelKey: 'nav.stats' },
    ],
  },
  {
    titleKey: 'nav.groupClass',
    items: [
      // The plan, homework and tests are its tabs.
      { route: 'classes', labelKey: 'nav.classes' },
    ],
  },
  {
    titleKey: 'nav.groupMore',
    items: [
      { route: 'garden', labelKey: 'nav.garden' },
      { route: 'cards', labelKey: 'nav.cards' },
      { route: 'games', labelKey: 'games.nav' },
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
 * are their own entry; the editors, results, and a student's or a test's
 * statistics sit under Classes — rather than lighting up *My progress* while a
 * teacher looks at a student.
 */
export function menuRouteOf(name: RouteName, params?: unknown): RouteName {
  if (name === 'stats') return params === undefined ? 'stats' : 'classes';
  if (name === 'homeworkEditor' || name === 'testEditor' || name === 'results') return 'classes';
  if (['builder', 'deckEditor', 'deck', 'import', 'ankiImport', 'addWord'].includes(name)) return 'myDecks';
  if (name === 'quiz' || name === 'review') return 'decks';
  if (name === 'karuta') return 'cards';
  return name;
}

/** Pages that are part of another one now, so old links and bookmarks still open. */
const MOVED: Record<string, { name: RouteName; params?: RouteParamList['classes'] }> = {
  homework: { name: 'classes', params: { tab: 'work' } },
  tests: { name: 'classes', params: { tab: 'work' } },
  classroom: { name: 'classes' },
};

/** The page an address names, or null when it names none. */
export function routeNamed(value: string): { name: RouteName; params?: RouteParamList['classes'] } | null {
  if (isRouteName(value)) return { name: value };
  return Object.prototype.hasOwnProperty.call(MOVED, value) ? MOVED[value] : null;
}

function isRouteName(value: string): value is RouteName {
  return Object.prototype.hasOwnProperty.call(ROUTES, value);
}
