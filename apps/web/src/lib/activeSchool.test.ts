import { beforeEach, describe, expect, it, vi } from 'vitest';
import { activeSchoolId, setActiveSchool, readSchoolItem, schoolKey } from './activeSchool';

const memoryStorage = () => {
  const store = new Map<string, string>();
  return {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => { store.set(k, String(v)); },
    removeItem: (k: string) => { store.delete(k); },
  };
};

describe('active school', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage());
    vi.stubGlobal('sessionStorage', memoryStorage());
  });

  it('keeps this tab on its school when another tab switches', () => {
    setActiveSchool(1);
    localStorage.setItem('active_school_id', '2'); // the other tab

    expect(activeSchoolId()).toBe('1');
  });

  it('starts a new tab on the last chosen school and then holds it', () => {
    localStorage.setItem('active_school_id', '2');
    expect(activeSchoolId()).toBe('2');

    localStorage.setItem('active_school_id', '3');

    expect(activeSchoolId()).toBe('2');
  });

  it('gives each school its own cache key', () => {
    setActiveSchool(2);
    localStorage.setItem('loans', 'school one data saved before keys were per school');

    expect(schoolKey('loans')).toBe('loans:2');
    expect(readSchoolItem('loans')).toBeNull();
  });

  it('lets school 1 still read what it saved before keys were per school', () => {
    setActiveSchool(1);
    localStorage.setItem('loans', 'old');

    expect(readSchoolItem('loans')).toBe('old');
  });
});
