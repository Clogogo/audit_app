import type { PaymentTypeOut } from '../../api/types';
import { fieldClass } from './shared';

// mirrors same_name_key in the API: capitals, spacing and a plural don't make a new name
export const nameKey = (name: string) =>
  name.trim().toLowerCase().split(/\s+/).map((w) => (w.length > 3 ? w.replace(/s$/, '') : w)).join(' ');

/** True when saving a payment called `name` would add it to the list. */
export const isNewName = (name: string, types: PaymentTypeOut[]) =>
  !!name.trim() && !types.some((t) => [t.label, ...(t.used_names ?? [])].some((n) => nameKey(n) === nameKey(name)));

interface Props {
  name: string;
  active: boolean;
  types: PaymentTypeOut[];
  onName: (name: string) => void;
  onActive: (active: boolean) => void;
}

/** Pick the name of an earlier payment or type a new one. */
export function PaymentNameField({ name, active, types, onName, onActive }: Props) {
  const offered = new Map(types.filter((t) => t.is_active).flatMap((t) => t.used_names ?? []).map((n) => [nameKey(n), n]));
  return (
    <div className="space-y-1.5">
      <input
        aria-label="Payment name"
        list="payment-names"
        value={name}
        onChange={(e) => onName(e.target.value)}
        maxLength={100}
        placeholder="e.g. School Fee"
        autoComplete="off"
        className={fieldClass}
      />
      <datalist id="payment-names">
        {[...offered].map(([key, n]) => <option key={key} value={n} />)}
      </datalist>
      {isNewName(name, types) && (
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          <input type="checkbox" checked={active} onChange={(e) => onActive(e.target.checked)} />
          Active: offer this new name next time
        </label>
      )}
    </div>
  );
}
