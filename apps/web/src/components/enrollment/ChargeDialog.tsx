import { useState } from 'react';
import { createCharge, updateCharge } from '../../api/client';
import type { Charge, Class, PaymentTypeOut } from '../../api/types';
import { cn } from '../../lib/utils';
import { PaymentNameField, isNewName } from './PaymentNameField';
import { Field, FormDialog, apiError, fieldClass } from './shared';

interface ChargeDialogProps {
  term: { id: number; name: string };
  classes: Class[];
  /** Students enrolled in this term — only they can be charged individually. */
  students: { student_id: number; student_name: string; class_code: string }[];
  types: PaymentTypeOut[];
  /** Preselects who the payment is for. */
  classCode?: string;
  studentId?: number;
  /** When set, edits its name and amount instead of creating. */
  charge?: Charge;
  onClose: () => void;
  onSaved: () => void;
}

export function ChargeDialog({ term, classes, students, types, classCode, studentId, charge, onClose, onSaved }: ChargeDialogProps) {
  const [target, setTarget] = useState<'class' | 'student'>(studentId ? 'student' : 'class');
  const [classValue, setClassValue] = useState(classCode ?? '');
  const [studentValue, setStudentValue] = useState(studentId ? String(studentId) : '');
  const [active, setActive] = useState(true);
  const [name, setName] = useState(charge?.name ?? '');
  const [amount, setAmount] = useState(charge ? String(charge.amount) : '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // opened from a student or class row: who it's for is already decided
  const fixedName = studentId
    ? students.find((s) => s.student_id === studentId)?.student_name
    : classes.find((c) => c.code === classCode)?.name;

  const save = async () => {
    const value = Number(amount);
    const finalName = name.trim();
    if (!charge && !(target === 'class' ? classValue : studentValue)) {
      return setError(target === 'class' ? 'Choose a class.' : 'Choose a student.');
    }
    if (!finalName) return setError('Give the payment a name.');
    if (!(value > 0)) return setError('Enter an amount greater than zero.');
    setSaving(true);
    setError(null);
    try {
      if (charge) {
        await updateCharge(charge.id, { name: finalName, amount: value });
      } else {
        await createCharge({
          name: finalName, amount: value, term_id: term.id,
          ...(target === 'class' ? { class_code: classValue } : { student_id: Number(studentValue) }),
          ...(isNewName(finalName, types) && !active ? { active: false } : {}),
        });
      }
      onSaved();
    } catch (err) {
      setError(apiError(err, 'Could not save the payment.'));
      setSaving(false);
    }
  };

  return (
    <FormDialog
      title={charge ? 'Edit payment' : 'New payment'}
      description={charge || fixedName ? `For ${charge?.target_name ?? fixedName}, ${term.name}` : `What is owed in ${term.name}`}
      submitLabel={charge ? 'Save changes' : 'Create payment'}
      saving={saving}
      error={error}
      onClose={onClose}
      onSubmit={save}
    >
      {!charge && !studentId && !classCode && (
        <>
          <fieldset>
            <legend className="mb-1.5 text-xs font-medium">Who is it for?</legend>
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
              {(['class', 'student'] as const).map((option) => (
                <label
                  key={option}
                  className={cn(
                    'cursor-pointer rounded-md px-3 py-1.5 text-center text-sm font-medium capitalize transition-colors focus-within:ring-2 focus-within:ring-ring',
                    target === option ? 'bg-background shadow-sm' : 'text-muted-foreground hover:text-foreground',
                  )}
                >
                  <input
                    type="radio"
                    name="target"
                    className="sr-only"
                    checked={target === option}
                    onChange={() => setTarget(option)}
                  />
                  {option}
                </label>
              ))}
            </div>
          </fieldset>

          {target === 'class' ? (
            <Field label="Class">
              <select value={classValue} onChange={(e) => setClassValue(e.target.value)} className={fieldClass}>
                <option value="">Select a class…</option>
                {classes.filter((c) => c.is_active).map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
              </select>
            </Field>
          ) : (
            <Field label="Student">
              <select value={studentValue} onChange={(e) => setStudentValue(e.target.value)} className={fieldClass}>
                <option value="">{students.length ? 'Select a student…' : 'No students enrolled this term'}</option>
                {students.map((s) => (
                  <option key={s.student_id} value={s.student_id}>{s.student_name} ({s.class_code})</option>
                ))}
              </select>
            </Field>
          )}

        </>
      )}

      <div>
        <span className="mb-1.5 block text-xs font-medium">Payment name</span>
        {charge ? (
          <input aria-label="Payment name" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} className={fieldClass} />
        ) : (
          <PaymentNameField name={name} active={active} types={types} onName={setName} onActive={setActive} />
        )}
      </div>
      <Field label={target === 'class' && !charge ? 'Amount per student (NGN)' : 'Amount (NGN)'}>
        <input type="number" inputMode="decimal" min="0" step="any" value={amount} onChange={(e) => setAmount(e.target.value)} className={fieldClass} />
      </Field>
    </FormDialog>
  );
}
