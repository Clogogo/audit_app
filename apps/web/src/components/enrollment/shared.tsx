import { useEffect, useState } from 'react';
import { AlertCircle } from 'lucide-react';
import { getTerms } from '../../api/client';
import type { Term } from '../../api/types';
import { cn } from '../../lib/utils';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';

export const fieldClass =
  'w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50';

export const money = (n: number) => `₦${n.toLocaleString('en-NG', { maximumFractionDigits: 2 })}`;

/** Local calendar date as YYYY-MM-DD (toISOString would give the UTC day). */
export const today = () => new Date().toLocaleDateString('en-CA');

export const apiError = (err: unknown, fallback: string) => {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
};

// the term picked on one page stays picked on the next
let chosenTerm: number | '' = '';

/** Saved terms, defaulting to the one last picked, else the one running today (else the latest). */
export function useTerms() {
  const [terms, setTerms] = useState<Term[]>([]);
  const [termId, setTermId] = useState<number | ''>('');
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    getTerms()
      .then((list) => {
        const now = today();
        const current = list.find((t) => t.id === chosenTerm)
          ?? list.find((t) => t.start_date <= now && now <= t.end_date) ?? list[0];
        setTerms(list);
        setTermId(current?.id ?? '');
      })
      .catch((err) => setError(apiError(err, 'Failed to load terms.')))
      .finally(() => setReady(true));
  }, []);

  const pick = (id: number | '') => { chosenTerm = id; setTermId(id); };

  // ready: the term list is in, so termId is the one to load
  return { ready, terms, termId, setTermId: pick, termError: error, term: terms.find((t) => t.id === termId) };
}

export function TermPicker({ terms, value, onChange }: { terms: Term[]; value: number | ''; onChange: (id: number | '') => void }) {
  return (
    <select
      aria-label="Term"
      value={value}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : '')}
      className={cn(fieldClass, 'w-auto min-w-40')}
    >
      <option value="">Select a term…</option>
      {terms.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
    </select>
  );
}

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="block text-xs font-medium text-foreground">{label}</span>
      {children}
    </label>
  );
}

export function ErrorNote({ children }: { children: React.ReactNode }) {
  if (!children) return null;
  return (
    <div role="alert" className="flex items-center gap-2 rounded-lg border border-destructive/20 bg-destructive/5 px-4 py-3 text-sm text-destructive">
      <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
      {children}
    </div>
  );
}

export function Progress({ value, max, label }: { value: number; max: number; label: string }) {
  const percent = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuenow={percent}
      aria-valuemin={0}
      aria-valuemax={100}
      className="h-1.5 overflow-hidden rounded-full bg-muted"
    >
      <div className="h-full rounded-full bg-primary" style={{ width: `${percent}%` }} />
    </div>
  );
}

interface FormDialogProps {
  title: string;
  description?: string;
  submitLabel: string;
  saving: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: () => void;
  children: React.ReactNode;
}

/** Mount it to open it, so each form starts from fresh state. */
export function FormDialog({ title, description, submitLabel, saving, error, onClose, onSubmit, children }: FormDialogProps) {
  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose(); }}>
      <DialogContent className="max-h-[90vh] max-w-md overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription className={description ? undefined : 'sr-only'}>{description ?? title}</DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
          <ErrorNote>{error}</ErrorNote>
          {children}
          <DialogFooter className="gap-2 sm:gap-0">
            <Button type="button" variant="outline" onClick={onClose} disabled={saving}>Cancel</Button>
            <Button type="submit" disabled={saving}>{saving ? 'Saving…' : submitLabel}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
