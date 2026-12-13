import { useCallback, useEffect, useState } from 'react';
import { BookOpen, Pencil, Plus } from 'lucide-react';
import { listCharges, listClasses, listEnrollmentsForTerm, listPaymentTypes, listTeachers } from '../api/client';
import type { Charge, Class, EnrollmentForTerm, PaymentTypeOut, Teacher } from '../api/types';
import { cn } from '../lib/utils';
import { ChargeDialog } from '../components/enrollment/ChargeDialog';
import { ClassDialog } from '../components/enrollment/ClassDialog';
import { StudentCharges } from '../components/enrollment/StudentCharges';
import { ErrorNote, Progress, TermPicker, apiError, money, useTerms } from '../components/enrollment/shared';
import { LoadingState, PageHeader } from '../components/shared';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '../components/ui/dialog';

export function Classes() {
  const { terms, term, termId, setTermId, termError } = useTerms();
  const [classes, setClasses] = useState<Class[]>([]);
  const [charges, setCharges] = useState<Charge[]>([]);
  const [roster, setRoster] = useState<EnrollmentForTerm[]>([]);
  const [types, setTypes] = useState<PaymentTypeOut[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openCode, setOpenCode] = useState<string | null>(null);
  const [editing, setEditing] = useState<Class | 'new' | null>(null);
  const [chargingCode, setChargingCode] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [cl, ty, te, ch, ro] = await Promise.all([
        listClasses(), listPaymentTypes(), listTeachers(),
        termId ? listCharges(termId) : [], termId ? listEnrollmentsForTerm(termId) : [],
      ]);
      setClasses(cl); setTypes(ty); setTeachers(te); setCharges(ch); setRoster(ro); setError(null);
    } catch (err) {
      setError(apiError(err, 'Failed to load classes.'));
    } finally {
      setLoading(false);
    }
  }, [termId]);

  useEffect(() => { load(); }, [load]);

  const open = classes.find((c) => c.code === openCode);
  const openStudents = roster.filter((r) => r.class_code === openCode);
  const openCharges = charges.filter((c) => c.class_code === openCode);

  return (
    <div className="space-y-6">
      <PageHeader
        icon={BookOpen}
        title="Classes"
        description="Open a class to see its payments and who has paid"
        action={{ label: 'Add class', icon: Plus, onClick: () => setEditing('new') }}
      />
      <TermPicker terms={terms} value={termId} onChange={setTermId} />
      <ErrorNote>{termError ?? error}</ErrorNote>

      {loading ? (
        <LoadingState />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {classes.map((c) => {
            const students = roster.filter((r) => r.class_code === c.code);
            // only payments linked to the class: a student's own extra ones are not the class's
            const fees = charges.filter((ch) => ch.class_code === c.code);
            const due = fees.reduce((sum, ch) => sum + ch.amount * ch.student_count, 0);
            const paid = fees.reduce((sum, ch) => sum + ch.collected, 0);
            const each = fees.reduce((sum, ch) => sum + ch.amount, 0);
            return (
              <li key={c.id}>
                <Card className={cn('h-full transition-shadow hover:shadow-md', !c.is_active && 'opacity-60')}>
                  <CardContent className="space-y-3 p-4">
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setOpenCode(c.code)}
                        className="min-w-0 rounded-sm text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <h2 className="truncate font-semibold hover:underline">{c.name}</h2>
                        <p className="font-mono text-xs text-muted-foreground">{c.code}</p>
                      </button>
                      <Button size="icon" variant="ghost" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c)}>
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                    <p className="truncate text-xs text-muted-foreground">
                      {c.teacher_name ? `Class teacher: ${c.teacher_name}` : 'No class teacher'}
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge variant="secondary">{students.length} {students.length === 1 ? 'student' : 'students'}</Badge>
                      <Badge variant="outline">{fees.length} {fees.length === 1 ? 'payment' : 'payments'}</Badge>
                      {!c.is_active && <Badge variant="outline">Inactive</Badge>}
                    </div>
                    <Progress value={paid} max={due} label={`Collected from ${c.name}`} />
                    <p className="text-xs text-muted-foreground tabular-nums">
                      {due ? `${money(paid)} of ${money(due)} collected` : 'Nothing owed yet'}
                    </p>
                    {each > 0 && students.length > 0 && (
                      <p className="text-xs text-muted-foreground tabular-nums">
                        {money(each)} × {students.length} {students.length === 1 ? 'student' : 'students'}
                      </p>
                    )}
                  </CardContent>
                </Card>
              </li>
            );
          })}
        </ul>
      )}

      {open && (
        <Dialog open onOpenChange={(o) => { if (!o) setOpenCode(null); }}>
          <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
            <DialogHeader>
              <DialogTitle>{open.name}</DialogTitle>
              <DialogDescription>
                {term ? term.name : 'Select a term to see payments'}
                {open.teacher_name && ` · Class teacher: ${open.teacher_name}`}
              </DialogDescription>
            </DialogHeader>
            {term && (
              <>
                <section className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold">Class payments</h3>
                    {open.is_active && (
                      <Button size="sm" onClick={() => setChargingCode(open.code)}>
                        <Plus className="h-3.5 w-3.5" /> Add payment
                      </Button>
                    )}
                  </div>
                  {openCharges.length === 0 ? (
                    <p className="text-sm text-muted-foreground">No class-wide payments yet.</p>
                  ) : (
                    <ul className="divide-y divide-border rounded-lg border">
                      {openCharges.map((ch) => (
                        <li key={ch.id} className="flex justify-between gap-3 px-3 py-2 text-sm">
                          <span className="truncate">{ch.name}</span>
                          <span className="shrink-0 tabular-nums">{money(ch.amount)} each</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
                <section className="space-y-3">
                  <h3 className="text-sm font-semibold">Students</h3>
                  {openStudents.length === 0 && (
                    <p className="text-sm text-muted-foreground">No students enrolled. Enroll them from the Students page.</p>
                  )}
                  {openStudents.map((r) => (
                    <div key={r.enrollment_id} className="rounded-lg border p-3">
                      <p className="text-sm font-semibold">{r.student_name}</p>
                      <StudentCharges row={r} onRecorded={load} />
                    </div>
                  ))}
                </section>
              </>
            )}
          </DialogContent>
        </Dialog>
      )}

      {chargingCode && term && (
        <ChargeDialog
          term={term}
          classes={classes}
          students={roster}
          types={types}
          classCode={chargingCode}
          onClose={() => setChargingCode(null)}
          onSaved={() => { setChargingCode(null); load(); }}
        />
      )}
      {editing && (
        <ClassDialog
          klass={editing === 'new' ? undefined : editing}
          term={term}
          charges={charges}
          types={types}
          teachers={teachers}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(); }}
        />
      )}
    </div>
  );
}
