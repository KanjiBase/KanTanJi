import { useMemo, useRef } from 'react';

import { useAuth } from '../context/AuthContext';
import { useGarden } from '../context/GardenContext';
import { useSync } from '../context/SyncContext';
import { useI18n } from '../i18n';
import { cachedDeckList, getOfflineDeck } from '../offline/cache';
import { enqueue, operation, pending } from '../offline/outbox';
import { keepPractice, readSchedule } from '../offline/schedule';
import type { DeckDetail } from '../types';
import { httpGameApi } from './api/http';
import { gameBambooOn, localGameApi } from './api/local';
import type { GameApi } from './api/types';

export type GameApiMode = 'local' | 'server';

/**
 * The game API for a game inside the app. `local` (the default) plays on the
 * device, offline, and hands in through the outbox; `server` calls the
 * external API with the app's sign-in, as an outside game would.
 */
export function useGameApi(mode: GameApiMode): GameApi {
  const { user, token } = useAuth();
  const { meaningLanguage } = useI18n();
  const { garden, rules } = useGarden();
  const { requestSync } = useSync();
  // Read when called, so a session in progress sees the garden as it is now.
  const latest = useRef({ garden, rules, token });
  latest.current = { garden, rules, token };

  return useMemo(() => {
    if (mode === 'server') return httpGameApi(() => latest.current.token);
    return localGameApi({
      user: user ? { display_name: user.display_name } : null,
      language: meaningLanguage,
      decks: async () => {
        const list = (await cachedDeckList()) ?? [];
        const decks = await Promise.all(list.map((deck) => getOfflineDeck(deck.id)));
        return decks.filter((deck): deck is DeckDetail => deck !== null);
      },
      schedule: readSchedule,
      rules: async () => latest.current.rules,
      garden: async () => {
        if (!latest.current.garden) throw new Error('The garden is not loaded yet.');
        return latest.current.garden;
      },
      gameBambooToday: async (now) => gameBambooOn(latest.current.garden ?? {}, await pending(), now),
      handIn: async (fields) => {
        if (user) {
          await enqueue('practice.finished', fields);
          requestSync();
        } else {
          // A guest's practice goes nowhere but the device's own copy.
          await keepPractice([operation('practice.finished', fields)]);
        }
      },
    });
  }, [mode, user, meaningLanguage, requestSync]);
}
