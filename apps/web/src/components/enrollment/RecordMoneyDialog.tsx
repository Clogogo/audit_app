import { useState } from 'react';
import type { BankPaymentCandidate } from '../../api/types';
import { Button } from '../ui/button';
import { Field, FormDialog, apiError, fieldClass, money, today } from './shared';

export interface MoneyIn { amount: number; date: string; description?: string; is_new_money: boolean }

interface Props {
  description: string;
  placeholder: string;
  owed: number;
  record: (money: MoneyIn, requestKey: string) => Promise<unknown>;
  link: (transactionId: number) => Promise<unknown>;
  onClose: () => void;
  onSaved: () => void;
}

/** Money typed in by hand; offers the bank's own record of it first, if there is one. */
export function RecordMoneyDialog({ description, placeholder, owed, record, link, onClose, onSaved }: Props) {
  const [amount, setAmount] = useState(String(Math.round(owed * 100) / 100));
  const [date, setDate] = useState(today);
  const [note, setNote] = useState('');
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
      await record({ amount: Number(amount), date, description: note.trim() || undefined, is_new_money: found.length > 0 }, requestKey);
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
      await link(transactionId);
      onSaved();
    } catch (err) {
      setError(apiError(err, 'Could not use this bank payment.'));
      setSaving(false);
    }
  };

  return (
    <FormDialog
      title="Record money received"
      description={description}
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
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder={placeholder} className={fieldClass} />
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
