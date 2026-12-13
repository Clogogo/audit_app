import { useState } from 'react';
import { CheckCircle2, CircleDashed, Circle, Undo2 } from 'lucide-react';
import { linkStudentPayment, recordStudentPayment, undoStudentPayment } from '../../api/client';
import type { BankPaymentCandidate, ChargeStatus, EnrollmentForTerm, Receipt } from '../../api/types';
import { cn } from '../../lib/utils';
import { ConfirmDialog } from '../ConfirmDialog';
import { Button } from '../ui/button';
import { ErrorNote, Field, FormDialog, apiError, fieldClass, money, today } from './shared';

/** Each payment a student owes this term, with a way to record money against it. */
export function StudentCharges({ row, onRecorded }: { row: EnrollmentForTerm; onRecorded: () => void }) {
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

  const extra = Math.round((row.amount_paid - row.charges.reduce((sum, c) => sum + c.paid, 0)) * 100) / 100;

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
                    {paid ? `Paid ${money(c.amount)}` : c.paid > 0 ? `${money(c.paid)} of ${money(c.amount)} paid` : `${money(c.amount)} unpaid`}
                  </p>
                </div>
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
      {extra > 0 && <p className="mt-2 text-xs text-muted-foreground">{money(extra)} paid above this term's fees. It is not carried over to next term.</p>}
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
          row={row}
          charge={recording}
          onClose={() => setRecording(null)}
          onSaved={() => { setRecording(null); onRecorded(); }}
        />
      )}
    </>
  );
}

function RecordMoneyDialog({ row, charge, onClose, onSaved }: {
  row: EnrollmentForTerm; charge: ChargeStatus; onClose: () => void; onSaved: () => void;
}) {
  const [amount, setAmount] = useState(String(Math.round((charge.amount - charge.paid) * 100) / 100));
  const [date, setDate] = useState(today);
  const [description, setDescription] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // one per dialog, so a retried save can't record the money twice
  const [requestKey] = useState(() => crypto.randomUUID());
  // bank money of the same amount that no student has yet; staff choose before anything is saved
  const [found, setFound] = useState<BankPaymentCandidate[]>([]);

  const save = async () => {
    if (!(Number(amount) > 0)) return setError('Enter an amount greater than zero.');
    if (!date) return setError('Choose the date the money was received.');
    setSaving(true);
    setError(null);
    try {
      await recordStudentPayment(row.student_id, {
        enrollment_id: row.enrollment_id, charge_id: charge.id, amount: Number(amount), date,
        description: description.trim() || undefined, is_new_money: found.length > 0,
      }, requestKey);
      onSaved();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: { bank_payments?: BankPaymentCandidate[] } } } }).response?.data?.detail;
      if (detail?.bank_payments) setFound(detail.bank_payments);
      else setError(apiError(err, 'Could not record the money.'));
      setSaving(false);
    }
  };

  const choose = async (transactionId: number) => {
    setSaving(true);
    setError(null);
    try {
      await linkStudentPayment(row.student_id, { enrollment_id: row.enrollment_id, transaction_id: transactionId, charge_id: charge.id });
      onSaved();
    } catch (err) {
      setError(apiError(err, 'Could not use this bank payment.'));
      setSaving(false);
    }
  };

  return (
    <FormDialog
      title="Record money received"
      description={`${charge.name} for ${row.student_name}. This also adds an income transaction.`}
      submitLabel={found.length ? 'None of these: record new money' : 'Record money'}
      saving={saving}
      error={error}
      onClose={onClose}
      onSubmit={save}
    >
      <Field label="Amount (NGN)">
        <input type="number" inputMode="decimal" min="0" step="any" value={amount} onChange={(e) => { setAmount(e.target.value); setFound([]); }} className={fieldClass} />
      </Field>
      <Field label="Date received">
        <input type="date" value={date} onChange={(e) => { setDate(e.target.value); setFound([]); }} className={fieldClass} />
      </Field>
      <Field label="Description (optional)">
        <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder={`${row.payment_reference} ${row.student_name}`} className={fieldClass} />
      </Field>
      {found.length > 0 && (
        <div role="alert" className="space-y-2 rounded-md border border-border bg-muted/40 p-3">
          <p className="text-sm font-medium">The bank already shows this amount. Is it one of these?</p>
          <ul className="divide-y divide-border">
            {found.map((p) => (
              <li key={p.id} className="flex items-center gap-3 py-2 text-xs">
                <span className="min-w-0 flex-1 break-words">{p.date} · {p.bank ? `${p.bank} · ` : ''}{p.description}</span>
                <span className="shrink-0 tabular-nums">{money(p.amount)}</span>
                <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => choose(p.id)} aria-label={`This is it: ${p.description}, ${p.date}`}>
                  This is it
                </Button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </FormDialog>
  );
}
