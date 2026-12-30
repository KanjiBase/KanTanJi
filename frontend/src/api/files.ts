import { Linking, Platform } from 'react-native';

import { API_BASE_URL } from '../config/env';
import type { ClassFile, ClassFiles } from '../types';
import { apiRequest } from './client';

const filesOf = (classroomId: string) => `/classrooms/${classroomId}/files`;

export const listFiles = (classroomId: string, signal?: AbortSignal) =>
  apiRequest<ClassFiles>(filesOf(classroomId), { signal });

export function uploadFile(classroomId: string, file: File): Promise<ClassFile> {
  const body = new FormData();
  body.append('file', file, file.name);
  return apiRequest<ClassFile>(filesOf(classroomId), { method: 'POST', body });
}

export const changeFile = (
  classroomId: string,
  fileId: string,
  body: { name?: string; always_available?: boolean },
) => apiRequest<ClassFiles>(`${filesOf(classroomId)}/${fileId}`, { method: 'PATCH', body });

export const deleteFile = (classroomId: string, fileId: string) =>
  apiRequest<ClassFiles>(`${filesOf(classroomId)}/${fileId}`, { method: 'DELETE' });

/**
 * Open a file in the browser. The server first gives an address that works for
 * a few minutes, as a browser cannot send who is asking along with a link.
 */
export async function openFile(fileId: string): Promise<void> {
  // Opened at once: a browser refuses a tab that comes a moment after the press.
  const tab = Platform.OS === 'web' ? window.open('', '_blank') : null;
  try {
    const { path } = await apiRequest<{ path: string }>(`/files/${fileId}/link`);
    const address = `${API_BASE_URL}${path}`;
    if (tab) {
      tab.opener = null;
      tab.location.replace(new URL(address, window.location.href).href);
    } else {
      await Linking.openURL(address);
    }
  } catch (error) {
    tab?.close();
    throw error;
  }
}
