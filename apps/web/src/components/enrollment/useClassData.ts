import { useCallback, useEffect, useRef, useState } from 'react';
import { listCharges, listClasses, listEnrollmentsForTerm, listPaymentTypes, listStudents, listTeachers } from '../../api/client';
import type { Charge, Class, EnrollmentForTerm, PaymentTypeOut, Student, Teacher } from '../../api/types';
import { apiError } from './shared';

/** Everything the class list and a class's own page read for one term. */
export function useClassData(termId: number | '', ready: boolean) {
  const [classes, setClasses] = useState<Class[]>([]);
  const [charges, setCharges] = useState<Charge[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [roster, setRoster] = useState<EnrollmentForTerm[]>([]);
  const [types, setTypes] = useState<PaymentTypeOut[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [loadedFor, setLoadedFor] = useState<number | ''>();
  const [error, setError] = useState<string | null>(null);

  // the term now chosen, and the one the lists on screen belong to
  const wanted = useRef(termId);
  const shown = useRef(termId);

  const load = useCallback(async () => {
    if (!ready) return;  // loading without the term would show everyone as not enrolled
    // read when called: a reload kept from an earlier term must load the chosen one
    const id = wanted.current;
    try {
      const [cl, st, ty, te, ch, ro] = await Promise.all([
        listClasses(), listStudents(), listPaymentTypes(), listTeachers(),
        id ? listCharges(id) : [], id ? listEnrollmentsForTerm(id) : [],
      ]);
      if (id !== wanted.current) return;
      shown.current = id;
      setClasses(cl); setStudents(st); setTypes(ty); setTeachers(te); setCharges(ch); setRoster(ro); setError(null);
    } catch (err) {
      if (id !== wanted.current) return;
      setError(apiError(err, 'Failed to load classes.'));
      // never leave another term's students and fees up to record money against
      if (shown.current !== id) { setStudents([]); setCharges([]); setRoster([]); }
    }
    setLoadedFor(id);
  }, [ready]);

  useEffect(() => { wanted.current = termId; load(); }, [load, termId]);

  return { classes, charges, students, roster, types, teachers, loading: loadedFor !== termId, error, setError, load };
}

/** Students matching a search on name, guardian or reference; active ones first. */
export function findStudents(students: Student[], roster: EnrollmentForTerm[], search: string): Student[] {
  const query = search.trim().toLowerCase();
  const references = new Map(roster.map((r) => [r.student_id, r.payment_reference]));
  return students
    .filter((s) => `${s.name} ${s.guardian_name ?? ''} ${references.get(s.id) ?? ''}`.toLowerCase().includes(query))
    .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.name.localeCompare(b.name));
}
