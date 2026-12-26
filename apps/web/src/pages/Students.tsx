import { useCallback, useEffect, useState } from 'react';
import { Users } from 'lucide-react';
import { listClasses, listEnrollmentsForTerm, listStudents, promoteStudents, updateStudent } from '../api/client';
import type { Class, Student } from '../api/types';
import { ErrorNote, TermPicker, apiError, fieldClass, useTerms } from '../components/enrollment/shared';
import { EmptyState, LoadingState, PageHeader, SearchBar } from '../components/shared';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';
import { cn } from '../lib/utils';

const plural = (n: number) => `${n} student${n === 1 ? '' : 's'}`;

export function Students() {
  const { terms, term, termId, setTermId, termError } = useTerms();
  const [students, setStudents] = useState<Student[]>([]);
  const [classes, setClasses] = useState<Class[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [inClass, setInClass] = useState('');
  const [picked, setPicked] = useState<number[]>([]);
  const [target, setTarget] = useState('');
  const [busy, setBusy] = useState(false);
  const [placed, setPlaced] = useState<Map<number, string>>(new Map());

  const load = useCallback(async () => {
    try {
      const [st, cl] = await Promise.all([listStudents(), listClasses()]);
      setStudents(st);
      setClasses(cl);
      setError(null);
    } catch (err) {
      setError(apiError(err, 'Failed to load students.'));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const canPromote = term?.term_number === 1;
  // who is already in the chosen first term; re-read after anything changes the roll
  useEffect(() => {
    setPlaced(new Map());
    if (!canPromote) return;
    let current = true;
    listEnrollmentsForTerm(term.id)
      .then((list) => { if (current) setPlaced(new Map(list.map((e) => [e.student_id, e.class_code]))); })
      .catch((err) => { if (current) setError(apiError(err, 'Failed to load this term.')); });
    return () => { current = false; };
  }, [term?.id, canPromote, students]);

  const run = async (action: () => Promise<unknown>, fallback: string) => {
    setBusy(true);
    setNote(null);
    try {
      await action();
      await load();
    } catch (err) {
      setError(apiError(err, fallback));
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = (s: Student) => run(
    () => updateStudent(s.id, { name: s.name, guardian_name: s.guardian_name, guardian_phone: s.guardian_phone, is_active: !s.is_active }),
    'Could not update the student.',
  );

  const promote = () => run(async () => {
    const { moved, skipped } = await promoteStudents(term!.id, target || null, selected);
    setPicked([]);
    setNote(`Moved ${plural(moved)} for ${term!.name}.`
      + (skipped ? ` ${plural(skipped)} not moved: already placed in this term, in the top class, or new this year.` : ''));
  }, 'Could not promote the students.');

  const className = (code?: string | null) => classes.find((c) => c.code === code)?.name ?? code ?? 'No class';
  const query = search.trim().toLowerCase();
  const shown = students
    .filter((s) => (!inClass || s.current_class === inClass)
      && `${s.name} ${s.current_payment_reference ?? ''}`.toLowerCase().includes(query))
    .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.name.localeCompare(b.name));
  // the class list is in school order, so the class above is the next one in use
  const above = (code?: string | null) => {
    const at = classes.findIndex((c) => c.code === code);
    return at < 0 ? undefined : classes.slice(at + 1).find((c) => c.is_active);
  };
  const classLine = (s: Student) => {
    const inTerm = placed.get(s.id);
    if (inTerm) return `${className(inTerm)} this term`;
    const next = canPromote && s.is_active ? above(s.current_class) : undefined;
    return className(s.current_class) + (next ? ` → ${next.name}` : '');
  };
  const choosable = shown.filter((s) => s.is_active).map((s) => s.id);
  const selected = choosable.filter((id) => picked.includes(id)); // never anyone the search has hidden
  const allPicked = choosable.length > 0 && selected.length === choosable.length;

  return (
    <div className="space-y-6">
      <PageHeader icon={Users} title="Students" description="Everyone on the roll, in one list" />
      <div className="flex flex-wrap items-center gap-3">
        <div className="w-full sm:w-auto sm:min-w-56 sm:flex-1">
          <SearchBar value={search} onChange={setSearch} placeholder="Search name or code…" resultCount={shown.length} />
        </div>
        <select aria-label="Filter by class" className={cn(fieldClass, 'w-auto')} value={inClass} onChange={(e) => { setInClass(e.target.value); setPicked([]); }}>
          <option value="">All classes</option>
          {classes.map((c) => <option key={c.id} value={c.code}>{c.name}</option>)}
        </select>
        <TermPicker terms={terms} value={termId} onChange={setTermId} />
      </div>
      <ErrorNote>{termError ?? error}</ErrorNote>
      {note && <p role="status" className="text-sm text-muted-foreground">{note}</p>}

      {canPromote ? (
        <Card>
          <CardContent className="flex flex-wrap items-center gap-3 p-4">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={allPicked} onChange={() => setPicked(allPicked ? [] : choosable)} />
              Select all shown
            </label>
            <label className="flex items-center gap-2 text-sm">
              Move to class
              <select className={cn(fieldClass, 'w-auto')} value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="">Next class up</option>
                {classes.filter((c) => c.is_active).map((c) => <option key={c.id} value={c.code}>{c.name}</option>)}
              </select>
            </label>
            <Button onClick={promote} disabled={busy || selected.length === 0}>Promote {plural(selected.length)}</Button>
          </CardContent>
        </Card>
      ) : (
        <p className="text-sm text-muted-foreground">To promote students, choose a first term in the term list.</p>
      )}

      {loading ? (
        <LoadingState />
      ) : shown.length === 0 ? (
        <EmptyState icon={Users} title="No students found" description="Try another name or class." />
      ) : (
        <Card>
          <ul className="divide-y">
            {shown.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 p-3">
                <div className="flex min-w-0 items-center gap-3">
                  {canPromote && (
                    <input
                      type="checkbox"
                      aria-label={`Select ${s.name}`}
                      disabled={!s.is_active}
                      checked={picked.includes(s.id)}
                      onChange={() => setPicked(picked.includes(s.id) ? picked.filter((id) => id !== s.id) : [...picked, s.id])}
                    />
                  )}
                  <div className="min-w-0">
                    <p className={cn('break-words font-medium', !s.is_active && 'text-muted-foreground')}>{s.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {classLine(s)}{s.current_payment_reference ? ` · ${s.current_payment_reference}` : ''}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {!s.is_active && <Badge variant="outline">Deactivated</Badge>}
                  <Button size="sm" variant="outline" disabled={busy} aria-label={`${s.is_active ? 'Deactivate' : 'Activate'} ${s.name}`} onClick={() => toggleActive(s)}>
                    {s.is_active ? 'Deactivate' : 'Activate'}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
