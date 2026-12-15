import { useState } from 'react';
import { createEnrollment, createStudent, setStudentDiscount, updateStudent } from '../../api/client';
import type { Charge, Class, EnrollmentForTerm, Student } from '../../api/types';
import { DiscountFields, draftOf, readDiscount } from './DiscountFields';
import { Field, FormDialog, apiError, fieldClass } from './shared';

/** Edits `student`; without one adds a student, and enrolls them when `into` is given. */
export function StudentDialog({ student, into, onClose, onSaved }: {
  student?: Student; into?: { term: { id: number; name: string }; klass: Class; fees: Charge[] }; onClose: () => void; onSaved: () => void;
}) {
  const [form, setForm] = useState({
    name: student?.name ?? '',
    guardian_name: student?.guardian_name ?? '',
    guardian_phone: student?.guardian_phone ?? '',
    is_active: student?.is_active ?? true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // one per dialog, so a retried save can't add the student twice
  const [requestKey] = useState(() => crypto.randomUUID());
  const [failed, setFailed] = useState(false);
  const [discount, setDiscount] = useState(draftOf());

  const save = async () => {
    if (!form.name.trim()) return setError('Student name is required.');
    const chosen = readDiscount(discount, into?.fees ?? []);
    if ('problem' in chosen) return setError(chosen.problem);
    setSaving(true);
    setError(null);
    try {
      if (student) await updateStudent(student.id, form);
      else await createStudent({ ...form, enroll: into && { term_id: into.term.id, class_code: into.klass.code, discount: chosen.discount } }, requestKey);
      onSaved();
    } catch (err) {
      // 409: an earlier try did save, and only its reply was lost
      if (!student && (err as { response?: { status?: number } }).response?.status === 409) return onSaved();
      setError(apiError(err, 'Could not save the student.'));
      setFailed(true);
      setSaving(false);
    }
  };

  return (
    <FormDialog
      title={student ? 'Edit student' : into ? `Add student to ${into.klass.name}` : 'Add student'}
      description={into && `Enrolls them for ${into.term.name}. Class payments apply straight away.`}
      submitLabel={student ? 'Save changes' : into ? 'Add and enroll' : 'Add student'}
      saving={saving}
      error={error}
      // a failed save may still have reached the server: reload on the way out
      onClose={failed ? onSaved : onClose}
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
      {into && <DiscountFields draft={discount} onChange={setDiscount} fees={into.fees} />}
      {student && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
          Active
        </label>
      )}
    </FormDialog>
  );
}

export function EnrollDialog({ student, term, classes, charges, onClose, onSaved }: {
  student: Student; term: { id: number; name: string }; classes: Class[]; charges: Charge[]; onClose: () => void; onSaved: () => void;
}) {
  const [classCode, setClassCode] = useState('');
  const [discount, setDiscount] = useState(draftOf());
  const fees = charges.filter((c) => c.student_id === student.id || (classCode && c.class_code === classCode));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    if (!classCode) return setError('Choose a class.');
    const chosen = readDiscount(discount, fees);
    if ('problem' in chosen) return setError(chosen.problem);
    setSaving(true);
    setError(null);
    try {
      await createEnrollment(student.id, { term_id: term.id, class_code: classCode, discount: chosen.discount });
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
      {classCode && <DiscountFields draft={discount} onChange={setDiscount} fees={fees} />}
    </FormDialog>
  );
}

/** Change or remove a student's discount for the term they are enrolled in. */
export function DiscountDialog({ row, onClose, onSaved }: { row: EnrollmentForTerm; onClose: () => void; onSaved: () => void }) {
  const [draft, setDraft] = useState(draftOf(row.discount));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fees = row.charges.map((c) => ({ id: c.id, name: c.name, amount: c.full_amount }));

  const save = async () => {
    const chosen = readDiscount(draft, fees);
    if ('problem' in chosen) return setError(chosen.problem);
    setSaving(true);
    setError(null);
    try {
      await setStudentDiscount(row.enrollment_id, chosen.discount);
      onSaved();
    } catch (err) {
      setError(apiError(err, 'Could not save the discount.'));
      setSaving(false);
    }
  };

  return (
    <FormDialog title={`Discount for ${row.student_name}`} description="Applies to this term only." submitLabel="Save"
      saving={saving} error={error} onClose={onClose} onSubmit={save}>
      <DiscountFields draft={draft} onChange={setDraft} fees={fees} />
    </FormDialog>
  );
}
