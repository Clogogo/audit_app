import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Pencil, Plus, UserPlus } from 'lucide-react';
import type { EnrollmentForTerm, Student } from '../api/types';
import { ChargeDialog } from '../components/enrollment/ChargeDialog';
import { ClassDialog } from '../components/enrollment/ClassDialog';
import { ClassSummary } from '../components/enrollment/ClassSummary';
import { DiscountDialog, EnrollDialog, StudentDialog } from '../components/enrollment/StudentDialogs';
import { StudentRow } from '../components/enrollment/StudentRow';
import { ErrorNote, TermPicker, money, useTerms } from '../components/enrollment/shared';
import { findStudents, useClassData } from '../components/enrollment/useClassData';
import { LoadingState, SearchBar } from '../components/shared';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';

/** One class and its students; `unenrolled` lists those with no class this term. */
export function ClassDetail() {
  const { code = '' } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { ready, terms, term, termId, setTermId, termError } = useTerms();
  const { classes, charges, students, roster, types, teachers, loading, error, setError, load } = useClassData(termId, ready);
  const [search, setSearch] = useState(params.get('q') ?? '');
  const [openStudent, setOpenStudent] = useState<number | null>(null);
  const [editingClass, setEditingClass] = useState(false);
  const [adding, setAdding] = useState(false);
  const [discounting, setDiscounting] = useState<EnrollmentForTerm | null>(null);
  const [editingStudent, setEditingStudent] = useState<Student | null>(null);
  const [enrolling, setEnrolling] = useState<Student | null>(null);
  const [charging, setCharging] = useState<{ classCode?: string; studentId?: number } | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  const copy = async (reference: string) => {
    try {
      await navigator.clipboard.writeText(reference);
      setCopied(reference);
      setTimeout(() => setCopied((c) => (c === reference ? null : c)), 1500);
    } catch {
      setError('Could not copy the account reference.');
    }
  };

  const unenrolled = code === 'unenrolled';
  const klass = classes.find((c) => c.code === code);
  const fees = charges.filter((ch) => ch.class_code === code);
  const rows = new Map(roster.map((r) => [r.student_id, r]));
  const here = findStudents(students, roster, search).filter((s) => rows.get(s.id)?.class_code === (unenrolled ? undefined : code));
  const title = unenrolled ? 'Not enrolled this term' : klass?.name;

  const back = (
    <Link to="/enrollment/classes" className="inline-flex items-center gap-1 rounded-sm text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> All classes
    </Link>
  );

  if (loading) return <LoadingState />;
  if (!title) return <div className="space-y-4">{back}<p>Class not found</p><ErrorNote>{error}</ErrorNote></div>;

  return (
    <div className="space-y-6">
      {back}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{title}</h1>
          <p className="text-sm text-muted-foreground">
            {klass ? `${klass.code} · ${klass.teacher_name ? `Class teacher: ${klass.teacher_name}` : 'No class teacher'}` : 'Enroll them to start tracking what they owe'}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <TermPicker terms={terms} value={termId} onChange={setTermId} />
          {klass && (
            <Button variant="outline" onClick={() => setEditingClass(true)}>
              <Pencil className="h-3.5 w-3.5" /> Edit class
            </Button>
          )}
        </div>
      </div>
      <ErrorNote>{termError ?? error}</ErrorNote>

      {klass && term && (
        <Card>
          <CardContent className="space-y-3 p-4">
            <ClassSummary klass={klass} charges={charges} roster={roster} />
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">Class payments</h2>
              {klass.is_active && (
                <Button size="sm" variant="outline" onClick={() => setCharging({ classCode: klass.code })}>
                  <Plus className="h-3.5 w-3.5" /> Add payment
                </Button>
              )}
            </div>
            {fees.length === 0 ? (
              <p className="text-sm text-muted-foreground">No class-wide payments yet.</p>
            ) : (
              <ul className="divide-y divide-border rounded-lg border">
                {fees.map((ch) => (
                  <li key={ch.id} className="flex justify-between gap-3 px-3 py-2 text-sm">
                    <span className="truncate">{ch.name}</span>
                    <span className="shrink-0 tabular-nums">{money(ch.amount)} each</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-56 flex-1">
          <SearchBar value={search} onChange={setSearch} placeholder="Search name or reference…" resultCount={here.length} />
        </div>
        {klass?.is_active && term && (
          <Button onClick={() => setAdding(true)}>
            <UserPlus className="h-3.5 w-3.5" /> Add student
          </Button>
        )}
      </div>
      {here.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {search.trim() ? 'No matching students.' : unenrolled ? 'Everyone has a class this term.' : 'No students enrolled yet.'}
        </p>
      ) : (
        <Card>
          <ul className="divide-y divide-border px-4">
            {here.map((s) => (
              <StudentRow
                key={s.id}
                student={s}
                row={rows.get(s.id)}
                open={openStudent === s.id}
                copied={!!copied && copied === rows.get(s.id)?.payment_reference}
                onToggle={() => setOpenStudent(openStudent === s.id ? null : s.id)}
                onCopy={copy}
                onEdit={() => setEditingStudent(s)}
                onEnroll={!rows.has(s.id) && term && s.is_active ? () => setEnrolling(s) : undefined}
                onAddPayment={() => setCharging({ studentId: s.id })}
                onDiscount={() => setDiscounting(rows.get(s.id) ?? null)}
                onChanged={load}
              />
            ))}
          </ul>
        </Card>
      )}

      {charging && term && (
        <ChargeDialog
          term={term}
          classes={classes}
          students={roster}
          types={types}
          classCode={charging.classCode}
          studentId={charging.studentId}
          onClose={() => setCharging(null)}
          onSaved={() => { setCharging(null); load(); }}
        />
      )}
      {editingClass && klass && (
        <ClassDialog
          klass={klass}
          term={term}
          charges={charges}
          types={types}
          teachers={teachers}
          onClose={() => setEditingClass(false)}
          onSaved={(saved) => {
            setEditingClass(false);
            if (saved !== code) navigate(`/enrollment/classes/${saved}`, { replace: true });
            load();
          }}
        />
      )}
      {editingStudent && (
        <StudentDialog
          student={editingStudent}
          onClose={() => setEditingStudent(null)}
          onSaved={() => { setEditingStudent(null); load(); }}
        />
      )}
      {adding && klass && term && (
        <StudentDialog
          into={{ term, klass, fees }}
          onClose={() => setAdding(false)}
          onSaved={() => { setAdding(false); load(); }}
        />
      )}
      {discounting && (
        <DiscountDialog row={discounting} onClose={() => setDiscounting(null)} onSaved={() => { setDiscounting(null); load(); }} />
      )}
      {enrolling && term && (
        <EnrollDialog
          student={enrolling}
          term={term}
          classes={classes.filter((c) => c.is_active)}
          charges={charges}
          onClose={() => setEnrolling(null)}
          onSaved={() => { setEnrolling(null); load(); }}
        />
      )}
    </div>
  );
}
