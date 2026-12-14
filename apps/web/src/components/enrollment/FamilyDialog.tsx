import { useState } from 'react';
import { ArrowDown, ArrowUp, X } from 'lucide-react';
import { createFamily, updateFamily } from '../../api/client';
import type { Family, Student } from '../../api/types';
import { Button } from '../ui/button';
import { Field, FormDialog, apiError, fieldClass } from './shared';

interface Props {
  family?: Family;
  students: Student[];
  families: Family[];
  onClose: () => void;
  onSaved: (family: Family) => void;
}

export function FamilyDialog({ family, students, families, onClose, onSaved }: Props) {
  const [name, setName] = useState(family?.name ?? '');
  const [guardian, setGuardian] = useState(family?.guardian_name ?? '');
  const [phone, setPhone] = useState(family?.guardian_phone ?? '');
  const [ids, setIds] = useState<number[]>(family?.student_ids ?? []);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // a student belongs to one family
  const taken = new Set(families.filter((f) => f.id !== family?.id).flatMap((f) => f.student_ids));
  const byId = new Map(students.map((s) => [s.id, s]));
  const free = students.filter((s) => s.is_active && !taken.has(s.id) && !ids.includes(s.id))
    .sort((a, b) => a.name.localeCompare(b.name));

  const move = (from: number, to: number) => {
    const next = [...ids];
    next.splice(to, 0, ...next.splice(from, 1));
    setIds(next);
  };

  const save = async () => {
    if (!name.trim()) return setError('Family name is required.');
    if (ids.length < 2) return setError('Add at least two students.');
    setSaving(true);
    setError(null);
    const body = { name, guardian_name: guardian || null, guardian_phone: phone || null, student_ids: ids };
    try {
      onSaved(family ? await updateFamily(family.id, body) : await createFamily(body));
    } catch (err) {
      setError(apiError(err, 'Could not save the family.'));
      setSaving(false);
    }
  };

  return (
    <FormDialog title={family ? 'Edit family' : 'Add family'} description="Family money clears one child at a time, in this order."
      submitLabel={family ? 'Save changes' : 'Add family'} saving={saving} error={error} onClose={onClose} onSubmit={save}>
      <Field label="Family name">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Okafor Family" maxLength={100} className={fieldClass} />
      </Field>
      <Field label="Guardian name">
        <input value={guardian} onChange={(e) => setGuardian(e.target.value)} className={fieldClass} />
      </Field>
      <Field label="Guardian phone">
        <input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} className={fieldClass} />
      </Field>
      {ids.length > 0 && (
        <ol className="divide-y divide-border rounded-lg border">
          {ids.map((id, i) => (
            <li key={id} className="flex items-center gap-1 px-3 py-1 text-sm">
              <span className="min-w-0 flex-1 truncate">{i + 1}. {byId.get(id)?.name}</span>
              <Button type="button" size="icon" variant="ghost" aria-label={`Move ${byId.get(id)?.name} up`} disabled={i === 0} onClick={() => move(i, i - 1)}>
                <ArrowUp className="h-3.5 w-3.5" />
              </Button>
              <Button type="button" size="icon" variant="ghost" aria-label={`Move ${byId.get(id)?.name} down`} disabled={i === ids.length - 1} onClick={() => move(i, i + 1)}>
                <ArrowDown className="h-3.5 w-3.5" />
              </Button>
              <Button type="button" size="icon" variant="ghost" aria-label={`Remove ${byId.get(id)?.name}`} onClick={() => setIds(ids.filter((x) => x !== id))}>
                <X className="h-3.5 w-3.5" />
              </Button>
            </li>
          ))}
        </ol>
      )}
      <Field label="Add a student">
        <select value="" onChange={(e) => e.target.value && setIds([...ids, Number(e.target.value)])} className={fieldClass}>
          <option value="">Select a student…</option>
          {free.map((s) => <option key={s.id} value={s.id}>{s.name}{s.current_payment_reference ? ` · ${s.current_payment_reference}` : ''}</option>)}
        </select>
      </Field>
    </FormDialog>
  );
}
