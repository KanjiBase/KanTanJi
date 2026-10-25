import type { AnalyzeResult } from '../types';
import { apiRequest } from './client';

/** Furigana and meanings for any text. `language` picks which meanings are shown. */
export function analyzeText(
  text: string,
  signal?: AbortSignal,
  language?: string,
): Promise<AnalyzeResult> {
  return apiRequest<AnalyzeResult>('/analyze', { method: 'POST', body: { text, language }, signal });
}
