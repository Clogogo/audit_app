// The school this tab is working in. sessionStorage is per tab, so switching school in one
// tab cannot redirect another tab's next save; localStorage only seeds newly opened tabs.
const KEY = 'active_school_id';

export function setActiveSchool(id: number | string): void {
  sessionStorage.setItem(KEY, String(id));
  localStorage.setItem(KEY, String(id));
}

export function clearActiveSchool(): void {
  sessionStorage.removeItem(KEY);
  localStorage.removeItem(KEY);
}

export function activeSchoolId(): string | null {
  const own = globalThis.sessionStorage?.getItem(KEY);
  if (own) return own;
  const last = localStorage.getItem(KEY);
  if (last) globalThis.sessionStorage?.setItem(KEY, last);
  return last;
}

/** A browser-storage key that belongs to the active school only. */
export const schoolKey = (key: string): string => `${key}:${activeSchoolId() ?? '1'}`;

/** Read a school-scoped item. School 1 also sees what it saved before keys carried the school. */
export function readSchoolItem(key: string): string | null {
  return localStorage.getItem(schoolKey(key))
    ?? ((activeSchoolId() ?? '1') === '1' ? localStorage.getItem(key) : null);
}

export function removeSchoolItem(key: string): void {
  localStorage.removeItem(schoolKey(key));
  if ((activeSchoolId() ?? '1') === '1') localStorage.removeItem(key);
}
