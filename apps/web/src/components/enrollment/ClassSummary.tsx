import type { Charge, Class, EnrollmentForTerm } from '../../api/types';
import { Badge } from '../ui/badge';
import { Progress, money } from './shared';

/** Head counts and what the class has paid towards its own fees. */
export function ClassSummary({ klass, charges, roster }: { klass: Class; charges: Charge[]; roster: EnrollmentForTerm[] }) {
  const members = roster.filter((r) => r.class_code === klass.code).length;
  // only payments linked to the class: a student's own extra ones are not the class's
  const fees = charges.filter((ch) => ch.class_code === klass.code);
  const due = fees.reduce((sum, ch) => sum + ch.amount * ch.student_count, 0);
  const paid = fees.reduce((sum, ch) => sum + ch.collected, 0);
  const each = fees.reduce((sum, ch) => sum + ch.amount, 0);
  const students = `${members} ${members === 1 ? 'student' : 'students'}`;

  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge variant="secondary">{students}</Badge>
        <Badge variant="outline">{fees.length} {fees.length === 1 ? 'payment' : 'payments'}</Badge>
        {!klass.is_active && <Badge variant="outline">Inactive</Badge>}
      </div>
      {due > 0 && (
        <>
          <Progress value={paid} max={due} label={`Collected from ${klass.name}`} />
          <p className="text-xs text-muted-foreground tabular-nums">{money(paid)} of {money(due)} collected</p>
          <p className="text-xs text-muted-foreground tabular-nums">{money(each)} × {students}</p>
        </>
      )}
    </>
  );
}
