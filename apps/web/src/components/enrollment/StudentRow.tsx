import { useState } from 'react';
import { Check, ChevronDown, Copy, FileText, Pencil, Plus, UserPlus } from 'lucide-react';
import type { EnrollmentForTerm, Student } from '../../api/types';
import { cn } from '../../lib/utils';
import { Badge } from '../ui/badge';
import { Button } from '../ui/button';
import { StudentCharges } from './StudentCharges';
import { StudentStatementDialog } from './StudentStatementDialog';
import { money } from './shared';

interface Props {
  student: Student;
  /** This term's enrollment, if any. */
  row?: EnrollmentForTerm;
  open: boolean;
  copied: boolean;
  onToggle: () => void;
  onCopy: (reference: string) => void;
  onEdit: () => void;
  onEnroll?: () => void;
  onAddPayment: () => void;
  onDiscount: () => void;
  onChanged: () => void;
}

/** One student: reference, balance, and their fees when opened. */
export function StudentRow({ student: s, row, open, copied, onToggle, onCopy, onEdit, onEnroll, onAddPayment, onDiscount, onChanged }: Props) {
  const [showStatement, setShowStatement] = useState(false);
  const balance = row ? Math.round((row.brought_forward + row.total_due - row.paid) * 100) / 100 : 0;
  return (
    <li className={cn('py-3', !s.is_active && 'opacity-60')}>
      <div className="flex flex-wrap items-center gap-3">
        <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
          {s.name.split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase()}
        </span>
        <div className="min-w-40 flex-1">
          <p className="truncate text-sm font-medium">{s.name}</p>
          <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
            {row && (
              <button type="button" onClick={() => onCopy(row.payment_reference)} aria-label={`Copy account reference ${row.payment_reference}`} className="flex items-center gap-1 rounded-sm font-mono hover:text-foreground">
                {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                {row.payment_reference}
              </button>
            )}
            {s.guardian_name && <span>{s.guardian_name}{s.guardian_phone ? ` · ${s.guardian_phone}` : ''}</span>}
            {!s.is_active && <span>Inactive</span>}
          </div>
        </div>

        {row?.discount && <Badge variant="secondary">Discount</Badge>}
        {row?.family_name && <Badge variant="outline">{row.family_name}</Badge>}
        {row && (row.total_due > 0 || row.brought_forward > 0) && (
          balance > 0
            ? <Badge variant="outline" className="tabular-nums">{money(balance)} owing</Badge>
            : <Badge variant="income">Paid up</Badge>
        )}

        <div className="flex shrink-0 items-center gap-1">
          <Button size="sm" variant="outline" onClick={() => setShowStatement(true)} aria-label={`Statement of Account for ${s.name}`}>
            <FileText className="h-3.5 w-3.5" /> Statement
          </Button>
          {onEnroll && (
            <Button size="sm" variant="outline" onClick={onEnroll}>
              <UserPlus className="h-3.5 w-3.5" /> Enroll
            </Button>
          )}
          <Button size="icon" variant="ghost" aria-label={`Edit ${s.name}`} onClick={onEdit}>
            <Pencil className="h-3.5 w-3.5" />
          </Button>
          {row && (
            <Button size="icon" variant="ghost" aria-label={`Payments for ${s.name}`} aria-expanded={open} onClick={onToggle}>
              <ChevronDown className={cn('h-4 w-4 transition-transform', open && 'rotate-180')} />
            </Button>
          )}
        </div>
      </div>

      {row && open && (
        <div className="mt-3 rounded-lg bg-muted/40 p-3 sm:ml-12">
          <StudentCharges row={row} onRecorded={onChanged} onDiscount={onDiscount} />
          <Button size="sm" variant="ghost" className="mt-2" onClick={onAddPayment}>
            <Plus className="h-3.5 w-3.5" /> Add payment for this student
          </Button>
          <Button size="sm" variant="ghost" className="mt-2" onClick={onDiscount}>
            Discount
          </Button>
        </div>
      )}
      {showStatement && <StudentStatementDialog studentId={s.id} studentName={s.name} onClose={() => setShowStatement(false)} />}
    </li>
  );
}
