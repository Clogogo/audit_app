import { useCallback, useEffect, useRef, useState } from 'react';
import { listFamilies, listFamiliesForTerm, listStudents } from '../../api/client';
import type { Family, FamilyTerm, Student } from '../../api/types';
import { apiError } from './shared';

/** Families, with their balances for one term, and the students to choose from. */
export function useFamilies(termId: number | '', ready: boolean) {
  const [families, setFamilies] = useState<Family[]>([]);
  const [balances, setBalances] = useState<FamilyTerm[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [loadedFor, setLoadedFor] = useState<number | ''>();
  const [error, setError] = useState<string | null>(null);
  // a late reply must not put another term's balances up
  const wanted = useRef(termId);

  const load = useCallback(async () => {
    if (!ready) return;
    const id = wanted.current;
    try {
      const [fa, st, ba] = await Promise.all([listFamilies(), listStudents(), id ? listFamiliesForTerm(id) : []]);
      if (id !== wanted.current) return;
      setFamilies(fa); setStudents(st); setBalances(ba); setError(null);
    } catch (err) {
      if (id !== wanted.current) return;
      setBalances([]);
      setError(apiError(err, 'Failed to load families.'));
    }
    setLoadedFor(id);
  }, [ready]);

  useEffect(() => { wanted.current = termId; load(); }, [load, termId]);

  return { families, balances, students, loading: loadedFor !== termId, error, setError, load };
}
