import { useState } from 'react';
import { createEnrollment, createStudent, updateStudent } from '../../api/client';
import type { Class, Student } from '../../api/types';
import { Field, FormDialog, apiError, fieldClass } from './shared';

/** Edits `student`; without one adds a student, and enrolls them when `into` is given. */
export function StudentDialog({ student, into, onClose, onSaved }: {
  student?: Student; into?: { term: { id: number; name: string }; klass: Class }; onClose: () => void; onSaved: () => void;
}) {
  const [form, setForm] = useState({
    name: student?.name ?? '',
    guardian_name: student?.guardian_name ?? '',
    guardian_phone: student?.guardian_phone ?? '',
    is_active: student?.is_active ?? true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // kept once saved, so retrying a failed enrollment doesn't add the student twice
  const [added, setAdded] = useState<Student | null>(null);

  const save = async () => {
    if (!form.name.trim()) return setError('Student name is required.');
    setSaving(true);
    setError(null);
    let saved = student ?? added;
    try {
      if (saved) await updateStudent(saved.id, form);
      else {
        saved = await createStudent(form);
        setAdded(saved);
      }
      if (into) await createEnrollment(saved.id, { term_id: into.term.id, class_code: into.klass.code });
      onSaved();
    } catch (err) {
      setError(into && saved
        ? `${form.name.trim()} was saved, but not enrolled. ${apiError(err, 'Try again.')}`
        : apiError(err, 'Could not save the student.'));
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
      // a student saved without a class still has to show up
      onClose={added ? onSaved : onClose}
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
      {student && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
          Active
        </label>
      )}
    </FormDialog>
  );
}

export function EnrollDialog({ student, term, classes, onClose, onSaved }: {
  student: Student; term: { id: number; name: string }; classes: Class[]; onClose: () => void; onSaved: () => void;
}) {
  const [classCode, setClassCode] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    if (!classCode) return setError('Choose a class.');
    setSaving(true);
    setError(null);
    try {
      await createEnrollment(student.id, { term_id: term.id, class_code: classCode });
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
    </FormDialog>
  );
}
