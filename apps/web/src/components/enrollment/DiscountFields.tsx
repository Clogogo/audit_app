import type { Discount } from '../../api/types';
import { Field, fieldClass, money } from './shared';

export interface DiscountDraft { type: '' | Discount['type']; value: string; charge_ids: number[] }
export interface Fee { id: number; name: string; amount: number }

export const draftOf = (d?: Discount | null): DiscountDraft =>
  d ? { type: d.type, value: String(d.value), charge_ids: d.charge_ids } : { type: '', value: '', charge_ids: [] };

/** The discount to save (null for no discount), or what is still missing. */
export function readDiscount(draft: DiscountDraft, fees: Fee[]): { discount: Discount | null } | { problem: string } {
  if (!draft.type) return { discount: null };
  const value = Number(draft.value);
  if (!(value > 0)) return { problem: 'Enter the discount.' };
  if (draft.type === 'percent' && value > 100) return { problem: "A percentage can't be over 100." };
  // ticks left over from another class don't count
  const charge_ids = draft.charge_ids.filter((id) => fees.some((f) => f.id === id));
  if (!charge_ids.length) return { problem: 'Tick the fees the discount applies to.' };
  return { discount: { type: draft.type, value, charge_ids } };
}

export function DiscountFields({ draft, onChange, fees }: { draft: DiscountDraft; onChange: (d: DiscountDraft) => void; fees: Fee[] }) {
  const toggle = (id: number) => onChange({
    ...draft,
    charge_ids: draft.charge_ids.includes(id) ? draft.charge_ids.filter((x) => x !== id) : [...draft.charge_ids, id],
  });
  return (
    <div className="space-y-3">
      <Field label="Discount">
        <select value={draft.type} onChange={(e) => onChange({ ...draft, type: e.target.value as DiscountDraft['type'] })} className={fieldClass}>
          <option value="">No discount (class fees)</option>
          <option value="percent">Percentage off</option>
          <option value="fixed">Fixed amount off</option>
        </select>
      </Field>
      {draft.type && (
        <>
          <Field label={draft.type === 'percent' ? 'Percent off' : 'Amount off (NGN)'}>
            <input type="number" inputMode="decimal" min="0" step="any" value={draft.value} onChange={(e) => onChange({ ...draft, value: e.target.value })} className={fieldClass} />
          </Field>
          <fieldset className="space-y-1">
            <legend className="mb-1 text-xs font-medium">Applies to</legend>
            {fees.length === 0 && <p className="text-sm text-muted-foreground">There are no fees to discount yet.</p>}
            {fees.map((f) => (
              <label key={f.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={draft.charge_ids.includes(f.id)} onChange={() => toggle(f.id)} />
                {f.name} · {money(f.amount)}
              </label>
            ))}
          </fieldset>
        </>
      )}
    </div>
  );
}
