import type { AnalyzeResult } from '../types';
import { apiRequest } from './client';

export function analyzeText(text: string, signal?: AbortSignal): Promise<AnalyzeResult> {
  return apiRequest<AnalyzeResult>('/analyze', { method: 'POST', body: { text }, signal });
}
