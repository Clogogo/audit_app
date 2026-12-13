import { useCallback, useEffect, useState } from 'react';
import { Check, ChevronDown, Copy, GraduationCap, Pencil, Plus, UserPlus } from 'lucide-react';
import {
  autoMatchStudentPayments, createEnrollment, createStudent, listClasses, listEnrollmentsForTerm, listPaymentTypes,
  listStudents, updateStudent,
} from '../api/client';
import type { Class, EnrollmentForTerm, PaymentTypeOut, Student } from '../api/types';
import { cn } from '../lib/utils';
import { ChargeDialog } from '../components/enrollment/ChargeDialog';
import { StudentCharges } from '../components/enrollment/StudentCharges';
import { ErrorNote, Field, FormDialog, TermPicker, apiError, fieldClass, money, useTerms } from '../components/enrollment/shared';
import { EmptyState, LoadingState, PageHeader, SearchBar } from '../components/shared';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';

export function Students() {
  const { terms, term, termId, setTermId, termError } = useTerms();
  const [students, setStudents] = useState<Student[]>([]);
  const [classes, setClasses] = useState<Class[]>([]);
  const [types, setTypes] = useState<PaymentTypeOut[]>([]);
  const [roster, setRoster] = useState<EnrollmentForTerm[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [classFilter, setClassFilter] = useState('');
  const [expanded, setExpanded] = useState<number | null>(null);
  const [editing, setEditing] = useState<Student | 'new' | null>(null);
  const [enrolling, setEnrolling] = useState<Student | null>(null);
  const [chargingId, setChargingId] = useState<number | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [matching, setMatching] = useState(false);
  const [matchNote, setMatchNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [st, cl, ty, ro] = await Promise.all([
        listStudents(), listClasses(), listPaymentTypes(), termId ? listEnrollmentsForTerm(termId) : [],
      ]);
      setStudents(st); setClasses(cl); setTypes(ty); setRoster(ro); setError(null);
    } catch (err) {
      setError(apiError(err, 'Failed to load students.'));
    } finally {
      setLoading(false);
    }
  }, [termId]);

  useEffect(() => { load(); }, [load]);

  const autoMatch = async () => {
    setMatching(true);
    setMatchNote(null);
    try {
      const { matched, held_for_review: held } = await autoMatchStudentPayments();
      await load();
      setMatchNote(`Matched ${matched} bank payment${matched !== 1 ? 's' : ''} to students.` +
        (held ? ` ${held} may already have been recorded by hand: check Duplicates.` : ''));
    } catch (err) {
      setError(apiError(err, 'Auto-Match failed.'));
    } finally {
      setMatching(false);
    }
  };

  const copy = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(code);
      setTimeout(() => setCopied((c) => (c === code ? null : c)), 1500);
    } catch {
      setError('Could not copy the account reference.');
    }
  };

  const rows = new Map(roster.map((r) => [r.student_id, r]));
  const shown = students
    .filter((s) => {
      const row = rows.get(s.id);
      return (!classFilter || row?.class_code === classFilter) &&
        `${s.name} ${s.guardian_name ?? ''} ${row?.payment_reference ?? ''}`.toLowerCase().includes(search.toLowerCase());
    })
    .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.name.localeCompare(b.name));

  return (
    <div className="space-y-6">
      <PageHeader
        icon={GraduationCap}
        title="Students"
        description="Enrollment, account references and what each student owes"
        action={{ label: 'Add student', icon: Plus, onClick: () => setEditing('new') }}
      />

      <div className="flex flex-wrap items-center gap-3">
        <TermPicker terms={terms} value={termId} onChange={setTermId} />
        <select aria-label="Class" value={classFilter} onChange={(e) => setClassFilter(e.target.value)} className={cn(fieldClass, 'w-auto')}>
          <option value="">All classes</option>
          {classes.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
        </select>
        <div className="min-w-56 flex-1">
          <SearchBar value={search} onChange={setSearch} placeholder="Search name or reference…" resultCount={shown.length} />
        </div>
        <Button variant="outline" onClick={autoMatch} disabled={matching} title="Give imported bank payments that carry a student's reference to that student">
          {matching ? 'Matching…' : 'Auto-Match bank payments'}
        </Button>
      </div>

      <ErrorNote>{termError ?? error}</ErrorNote>
      {matchNote && <p role="status" className="text-sm text-muted-foreground">{matchNote}</p>}

      {loading ? (
        <LoadingState />
      ) : shown.length === 0 ? (
        <EmptyState
          icon={GraduationCap}
          title={students.length ? 'No matching students' : 'No students yet'}
          description={students.length ? 'Try a different search or class.' : 'Add your first student, then enroll them in a class.'}
        />
      ) : (
        <Card>
          <ul className="divide-y divide-border">
            {shown.map((s) => {
              const row = rows.get(s.id);
              const balance = row ? row.total_due - row.charges.reduce((sum, c) => sum + c.paid, 0) : 0;
              const isOpen = expanded === s.id;
              return (
                <li key={s.id} className={cn('px-4 py-3', !s.is_active && 'opacity-60')}>
                  <div className="flex flex-wrap items-center gap-3">
                    <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                      {s.name.split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase()}
                    </span>
                    <div className="min-w-40 flex-1">
                      <p className="truncate text-sm font-medium">{s.name}</p>
                      <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                        {row ? (
                          <>
                            <span>{classes.find((c) => c.code === row.class_code)?.name ?? row.class_code}</span>
                            <button type="button" onClick={() => copy(row.payment_reference)} aria-label={`Copy account reference ${row.payment_reference}`} className="flex items-center gap-1 rounded-sm font-mono hover:text-foreground">
                              {copied === row.payment_reference ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                              {row.payment_reference}
                            </button>
                          </>
                        ) : (
                          <span>Not enrolled this term</span>
                        )}
                        {s.guardian_name && <span>{s.guardian_name}{s.guardian_phone ? ` · ${s.guardian_phone}` : ''}</span>}
                        {!s.is_active && <span>Inactive</span>}
                      </div>
                    </div>

                    {row && row.total_due > 0 && (
                      balance > 0
                        ? <Badge variant="outline" className="tabular-nums">{money(balance)} owing</Badge>
                        : <Badge variant="income">Paid up</Badge>
                    )}

                    <div className="flex shrink-0 items-center gap-1">
                      {!row && term && s.is_active && (
                        <Button size="sm" variant="outline" onClick={() => setEnrolling(s)}>
                          <UserPlus className="h-3.5 w-3.5" /> Enroll
                        </Button>
                      )}
                      <Button size="icon" variant="ghost" aria-label={`Edit ${s.name}`} onClick={() => setEditing(s)}>
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                      {row && (
                        <Button size="icon" variant="ghost" aria-label={`Payments for ${s.name}`} aria-expanded={isOpen} onClick={() => setExpanded(isOpen ? null : s.id)}>
                          <ChevronDown className={cn('h-4 w-4 transition-transform', isOpen && 'rotate-180')} />
                        </Button>
                      )}
                    </div>
                  </div>

                  {row && isOpen && (
                    <div className="mt-3 rounded-lg bg-muted/40 p-3 sm:ml-12">
                      <StudentCharges row={row} onRecorded={load} />
                      <Button size="sm" variant="ghost" className="mt-2" onClick={() => setChargingId(s.id)}>
                        <Plus className="h-3.5 w-3.5" /> Add payment for this student
                      </Button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </Card>
      )}

      {chargingId !== null && term && (
        <ChargeDialog
          term={term}
          classes={classes}
          students={roster}
          types={types}
          studentId={chargingId}
          onClose={() => setChargingId(null)}
          onSaved={() => { setChargingId(null); load(); }}
        />
      )}
      {editing && (
        <StudentDialog
          student={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(); }}
        />
      )}
      {enrolling && term && (
        <EnrollDialog
          student={enrolling}
          term={term}
          classes={classes.filter((c) => c.is_active)}
          onClose={() => setEnrolling(null)}
          onSaved={() => { setEnrolling(null); load(); }}
        />
      )}
    </div>
  );
}

function StudentDialog({ student, onClose, onSaved }: { student?: Student; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({
    name: student?.name ?? '',
    guardian_name: student?.guardian_name ?? '',
    guardian_phone: student?.guardian_phone ?? '',
    is_active: student?.is_active ?? true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    if (!form.name.trim()) return setError('Student name is required.');
    setSaving(true);
    setError(null);
    try {
      if (student) await updateStudent(student.id, form);
      else await createStudent(form);
      onSaved();
    } catch (err) {
      setError(apiError(err, 'Could not save the student.'));
      setSaving(false);
    }
  };

  return (
    <FormDialog
      title={student ? 'Edit student' : 'Add student'}
      submitLabel={student ? 'Save changes' : 'Add student'}
      saving={saving}
      error={error}
      onClose={onClose}
      onSubmit={save}
    >
      <Field label="Name">
        <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Chidinma Okafor" className={fieldClass} />
      </Field>
      <Field label="Guardian name">
        <input value={form.guardian_name} onChange={(e) => setForm({ ...form, guardian_name: e.target.value })} className={fieldClass} />
      </Field>
      <Field label="Guardian phone">
        <input type="tel" value={form.guardian_phone} onChange={(e) => setForm({ ...form, guardian_phone: e.target.value })} className={fieldClass} />
      </Field>
      {student && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
          Active
        </label>
      )}
    </FormDialog>
  );
}

function EnrollDialog({ student, term, classes, onClose, onSaved }: {
  student: Student; term: { id: number; name: string }; classes: Class[]; onClose: () => void; onSaved: () => void;
}) {
  const [classCode, setClassCode] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    if (!classCode) return setError('Choose a class.');
    setSaving(true);
    setError(null);
    try {
      await createEnrollment(student.id, { term_id: term.id, class_code: classCode });
      onSaved();
    } catch (err) {
      setError(apiError(err, 'Could not enroll the student.'));
      setSaving(false);
    }
  };

  return (
    <FormDialog
      title={`Enroll ${student.name}`}
      description={`For ${term.name}. Their class payments apply straight away.`}
      submitLabel="Enroll"
      saving={saving}
      error={error}
      onClose={onClose}
      onSubmit={save}
    >
      <Field label="Class">
        <select value={classCode} onChange={(e) => setClassCode(e.target.value)} className={fieldClass}>
          <option value="">Select a class…</option>
          {classes.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
        </select>
      </Field>
    </FormDialog>
  );
}
