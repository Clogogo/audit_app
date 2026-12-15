import { useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { createClass, updateClass } from '../../api/client';
import type { Charge, Class, NewCharge, PaymentTypeOut, Teacher } from '../../api/types';
import { Button } from '../ui/button';
import { PaymentNameField, isNewName, nameKey } from './PaymentNameField';
import { Field, FormDialog, apiError, fieldClass, money } from './shared';

interface ClassDialogProps {
  klass?: Class;
  term?: { id: number; name: string };
  /** Every payment of this term: this class's own, plus ones it can copy. */
  charges: Charge[];
  types: PaymentTypeOut[];
  teachers: Teacher[];
  onClose: () => void;
  /** Given the code the class now has, which may be a new one. */
  onSaved: (code: string) => void;
}

// same name and amount is the same payment to a parent, however it was filed
const keyOf = (c: NewCharge) => `${nameKey(c.name)}|${c.amount}`;

export function ClassDialog({ klass, term, charges, types, teachers, onClose, onSaved }: ClassDialogProps) {
  const activeTypes = types.filter((t) => t.is_active);
  const own = charges.filter((c) => klass && c.class_code === klass.code);
  const [code, setCode] = useState(klass?.code ?? '');
  const [name, setName] = useState(klass?.name ?? '');
  const [active, setActive] = useState(klass?.is_active ?? true);
  const [teacherId, setTeacherId] = useState(klass?.teacher_id ? String(klass.teacher_id) : '');
  const [removed, setRemoved] = useState<number[]>([]);
  const [added, setAdded] = useState<NewCharge[]>([]);
  const [chargeActive, setChargeActive] = useState(true);
  const [chargeName, setChargeName] = useState('');
  const [amount, setAmount] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const draft: NewCharge | null = chargeName.trim() && Number(amount) > 0
    ? {
        name: chargeName.trim(), amount: Number(amount),
        ...(isNewName(chargeName, types) && !chargeActive ? { active: false } : {}),
      }
    : null;

  const kept = own.filter((c) => !removed.includes(c.id));
  const taken = new Set([...kept, ...added].map(keyOf));
  // other classes' payments (and ones just deleted here), once each
  const choices = new Map(
    charges
      .filter((c) => c.class_code && (removed.includes(c.id) || activeTypes.some((t) => t.key === c.payment_type)))
      .filter((c) => !taken.has(keyOf(c)))
      .map((c) => [keyOf(c), c]),
  );

  const choose = (key: string) => {
    const choice = choices.get(key);
    if (!choice) return;
    // choosing a deleted one keeps it, rather than making a second copy
    const back = own.find((c) => removed.includes(c.id) && keyOf(c) === key);
    if (back) setRemoved(removed.filter((id) => id !== back.id));
    else setAdded([...added, { name: choice.name, amount: choice.amount, payment_type: choice.payment_type }]);
  };

  const duplicate = 'This class already has that payment.';
  const addDraft = () => {
    if (!draft) return setError('Give the new payment a name and an amount greater than zero.');
    if (taken.has(keyOf(draft))) return setError(duplicate);
    setAdded([...added, draft]);
    setChargeName('');
    setChargeActive(true);
    setAmount('');
    setError(null);
  };

  const save = async () => {
    if (!code.trim() || !name.trim()) return setError('Code and name are both required.');
    // half a new payment must not be silently dropped
    if (!draft && (chargeName.trim() || amount)) return setError('Give the new payment a name and an amount greater than zero.');
    if (draft && taken.has(keyOf(draft))) return setError(duplicate);
    setSaving(true);
    setError(null);
    // a filled-in row counts even if "Add" wasn't pressed
    const add_charges = [...added, ...(draft ? [draft] : [])];
    const body = { name: name.trim(), teacher_id: teacherId ? Number(teacherId) : null, term_id: term?.id, add_charges };
    try {
      const newCode = klass?.code_locked ? undefined : code.trim();
      if (klass) await updateClass(klass.id, { ...body, code: newCode, is_active: active, remove_charge_ids: removed });
      else await createClass({ ...body, code: code.trim() });
      onSaved(code.trim());
    } catch (err) {
      setError(apiError(err, 'Could not save the class.'));
      setSaving(false);
    }
  };

  const row = (name: string, price: number, onRemove?: () => void) => (
    <>
      <span className="flex-1 truncate">
        {name}
        {!onRemove && <span className="text-xs text-muted-foreground"> (money recorded)</span>}
      </span>
      <span className="tabular-nums">{money(price)}</span>
      {onRemove ? (
        <Button type="button" size="icon" variant="ghost" aria-label={`Remove ${name}`} onClick={onRemove}>
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      ) : (
        <span className="w-10 shrink-0" />
      )}
    </>
  );
  const rowClass = 'flex items-center gap-2 px-3 py-1 text-sm';

  return (
    <FormDialog
      title={klass ? `Edit ${klass.name}` : 'Add class'}
      submitLabel={klass ? 'Save changes' : 'Add class'}
      saving={saving}
      error={error}
      onClose={onClose}
      onSubmit={save}
    >
      <Field label={klass?.code_locked ? "Code (used by students, payments or bank records, so it can't change)" : 'Code (used in payment references)'}>
        {/* the reference parser only reads a letter followed by up to 3 letters/digits */}
        <input
          value={code}
          disabled={klass?.code_locked}
          maxLength={4}
          pattern="[A-Z][A-Z0-9]*"
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          className={fieldClass}
        />
      </Field>
      <Field label="Name">
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} className={fieldClass} />
      </Field>
      <Field label="Class teacher">
        <select value={teacherId} onChange={(e) => setTeacherId(e.target.value)} className={fieldClass}>
          <option value="">No class teacher</option>
          {/* keep the current teacher selectable even if since deactivated */}
          {klass?.teacher_id && !teachers.some((t) => t.id === klass.teacher_id) && (
            <option value={klass.teacher_id}>{klass.teacher_name} (inactive)</option>
          )}
          {teachers.map((t) => <option key={t.id} value={t.id}>{t.full_name}{t.role ? ` · ${t.role}` : ''}</option>)}
        </select>
      </Field>
      {klass && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
          Active
        </label>
      )}

      <fieldset className="space-y-2">
        <legend className="mb-1 text-xs font-medium">
          {term ? `Payments for ${term.name} (every student in the class owes these)` : 'Payments'}
        </legend>
        {!term ? (
          <p className="text-sm text-muted-foreground">Select a term on the Classes page to link payments.</p>
        ) : (
          <>
            {kept.length + added.length > 0 ? (
              <ul className="max-h-48 divide-y divide-border overflow-y-auto rounded-lg border">
                {kept.map((c) => (
                  <li key={c.id} className={rowClass}>
                    {row(c.name, c.amount, !c.removable ? undefined : () => setRemoved([...removed, c.id]))}
                  </li>
                ))}
                {added.map((c, i) => (
                  <li key={i} className={rowClass}>
                    {row(c.name, c.amount, () => setAdded(added.filter((_, j) => j !== i)))}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">No payments for this class yet.</p>
            )}
            {choices.size > 0 && (
              <select aria-label="Choose an existing payment" value="" onChange={(e) => choose(e.target.value)} className={fieldClass}>
                <option value="">Choose an existing payment…</option>
                {[...choices].map(([key, c]) => <option key={key} value={key}>{c.name} · {money(c.amount)}</option>)}
              </select>
            )}
            <div className="space-y-2 rounded-lg bg-muted/40 p-2">
              <p className="text-xs text-muted-foreground">New payment</p>
              <PaymentNameField name={chargeName} active={chargeActive} types={types} onName={setChargeName} onActive={setChargeActive} />
              <div className="flex gap-2">
                <input aria-label="Amount (NGN)" type="number" inputMode="decimal" min="0" step="any" placeholder="Amount" value={amount} onChange={(e) => setAmount(e.target.value)} className={fieldClass} />
                <Button type="button" variant="outline" onClick={addDraft}>
                  <Plus className="h-3.5 w-3.5" /> Add
                </Button>
              </div>
            </div>
          </>
        )}
      </fieldset>
    </FormDialog>
  );
}
