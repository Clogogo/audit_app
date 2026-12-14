import { useState } from 'react';
import { CheckCircle2, CircleDashed, Circle, Pencil, Undo2 } from 'lucide-react';
import { linkStudentPayment, recordStudentPayment, undoStudentPayment } from '../../api/client';
import type { ChargeStatus, EnrollmentForTerm, Receipt } from '../../api/types';
import { cn } from '../../lib/utils';
import { ConfirmDialog } from '../ConfirmDialog';
import { Button } from '../ui/button';
import { RecordMoneyDialog } from './RecordMoneyDialog';
import { ErrorNote, apiError, money } from './shared';

/** Each payment a student owes this term, with a way to record money against it. */
export function StudentCharges({ row, onRecorded, onDiscount }: { row: EnrollmentForTerm; onRecorded: () => void; onDiscount?: () => void }) {
  const [recording, setRecording] = useState<ChargeStatus | null>(null);
  const [undoing, setUndoing] = useState<Receipt | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const undo = async () => {
    if (!undoing) return;
    setBusy(true);
    setError(null);
    try {
      await undoStudentPayment(undoing.id);
      onRecorded();
    } catch (err) {
      setError(apiError(err, 'Could not undo this record.'));
    } finally {
      setBusy(false);
      setUndoing(null);
    }
  };

  return (
    <>
      {row.charges.length === 0 ? (
        <p className="text-sm text-muted-foreground">No payments for this student this term.</p>
      ) : (
        <ul className="divide-y divide-border">
          {row.charges.map((c) => {
            const paid = c.paid >= c.amount;
            const Icon = paid ? CheckCircle2 : c.paid > 0 ? CircleDashed : Circle;
            return (
              <li key={c.id} className="flex items-center gap-3 py-2">
                <Icon className={cn('h-4 w-4 shrink-0', paid ? 'text-income' : 'text-muted-foreground')} aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{c.name}</p>
                  <p className="text-xs text-muted-foreground tabular-nums">
                    {c.amount === 0 ? 'Waived' : paid ? `Paid ${money(c.amount)}` : c.paid > 0 ? `${money(c.paid)} of ${money(c.amount)} paid` : `${money(c.amount)} unpaid`}
                    {c.amount < c.full_amount && ` · ${money(c.full_amount - c.amount)} discount`}
                  </p>
                </div>
                {c.amount < c.full_amount && onDiscount && (
                  <Button size="sm" variant="ghost" onClick={onDiscount} aria-label={`Edit discount on ${c.name}, ${row.student_name}`}>
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </Button>
                )}
                {!paid && (
                  <Button size="sm" variant="outline" onClick={() => setRecording(c)} aria-label={`Record money for ${c.name}, ${row.student_name}`}>
                    Record money
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <div className="mt-2 space-y-0.5 text-xs text-muted-foreground tabular-nums">
        {row.brought_forward > 0 && <p className="font-medium text-foreground">{money(row.brought_forward)} still owed from earlier terms. It is paid first.</p>}
        {row.from_family > 0 && <p>{money(row.from_family)} of this term was paid by family money ({row.family_name}).</p>}
        {row.from_other_terms > 0 && <p>{money(row.from_other_terms)} of this term was paid from money received in another term.</p>}
        {row.credit > 0 && <p>{money(row.credit)} in credit. It goes to the next fees.</p>}
      </div>
      {row.receipts.length > 0 && (
        <div className="mt-3 border-t border-border pt-2">
          <p className="text-xs font-medium text-muted-foreground">Money received</p>
          <ul>
            {row.receipts.map((r) => (
              <li key={r.id} className="flex items-center gap-2 py-1 text-xs">
                <span className="min-w-0 flex-1 break-words">{r.label}</span>
                <span className="text-muted-foreground">{r.date}</span>
                <span className="tabular-nums">{money(r.amount)}</span>
                <Button size="sm" variant="ghost" onClick={() => setUndoing(r)} aria-label={`Undo ${money(r.amount)} for ${r.label}, ${row.student_name}`}>
                  <Undo2 className="h-3.5 w-3.5" /> Undo
                </Button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <ErrorNote>{error}</ErrorNote>
      <ConfirmDialog
        open={!!undoing}
        title="Undo this money?"
        description={!undoing ? '' : undoing.match_method === 'manual'
          ? `${money(undoing.amount)} for ${row.student_name} will be removed, along with its income transaction.`
          : `${money(undoing.amount)} will be unlinked from ${row.student_name}. The bank transaction is kept.`}
        confirmLabel="Undo"
        loading={busy}
        onConfirm={undo}
        onCancel={() => setUndoing(null)}
      />
      {recording && (
        <RecordMoneyDialog
          description={`${recording.name} for ${row.student_name}. This also adds an income transaction.`}
          placeholder={`${row.payment_reference} ${row.student_name}`}
          owed={recording.amount - recording.paid}
          record={(money, key) => recordStudentPayment(row.student_id, { ...money, enrollment_id: row.enrollment_id, charge_id: recording.id }, key)}
          link={(transaction_id) => linkStudentPayment(row.student_id, { enrollment_id: row.enrollment_id, transaction_id, charge_id: recording.id })}
          onClose={() => setRecording(null)}
          onSaved={() => { setRecording(null); onRecorded(); }}
        />
      )}
    </>
  );
}
