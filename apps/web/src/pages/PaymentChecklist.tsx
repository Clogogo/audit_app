import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Check, ClipboardCheck, X } from 'lucide-react';
import { getPaymentChecklist, getReceiptPhoto, uploadReceipt, type ChecklistRow } from '../api/client';
import { ErrorNote, Field, TermPicker, apiError, fieldClass, money, useTerms } from '../components/enrollment/shared';
import { EmptyState, LoadingState, PageHeader } from '../components/shared';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '../components/ui/dialog';
import { shrinkPhoto } from '../lib/receiptPhoto';
import { cn } from '../lib/utils';

function Mark({ done, label }: { done: boolean; label: string }) {
  const Icon = done ? Check : X;
  return (
    <span
      aria-label={`${label}: ${done ? 'yes' : 'no'}`}
      role="img"
      className={cn(
        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium',
        done ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300' : 'bg-muted text-muted-foreground',
      )}
    >
      <Icon className="h-3 w-3" aria-hidden="true" />
      {label}
    </span>
  );
}

function ReceiptDialog({ row, onClose, onSaved }: { row: ChecklistRow; onClose: () => void; onSaved: () => void }) {
  const [number, setNumber] = useState(row.receipt_number ?? '');
  const [file, setFile] = useState<File | null>(null);
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!file || row.payment_id === null) return;
    setBusy(true);
    setError(null);
    try {
      await uploadReceipt(row.payment_id, number.trim(), await shrinkPhoto(file));
      onSaved();
    } catch (err) {
      setError(apiError(err, 'Could not upload the receipt.'));
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Upload receipt</DialogTitle>
          <DialogDescription>{row.student_name} · {money(row.amount)} · {row.date}</DialogDescription>
        </DialogHeader>
        <form onSubmit={save} className="space-y-4">
          <Field label="Receipt number">
            <input className={fieldClass} value={number} maxLength={30} required onChange={(e) => setNumber(e.target.value)} />
          </Field>
          <Field label="Photo of the receipt">
            <input type="file" accept="image/jpeg,image/png" className={fieldClass} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
            The receipt is for {row.student_name}
          </label>
          <ErrorNote>{error}</ErrorNote>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={busy || !file || !number.trim() || !checked}>
              {busy ? 'Saving…' : 'Save receipt'}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function PaymentChecklist() {
  const { ready, terms, termId, setTermId, termError } = useTerms();
  const [rows, setRows] = useState<ChecklistRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [uploading, setUploading] = useState<ChecklistRow | null>(null);
  const [photo, setPhoto] = useState<{ url: string; number: string } | null>(null);

  const load = useCallback(async () => {
    if (!termId) { setRows([]); return; }
    try {
      setRows(await getPaymentChecklist(termId));
      setError(null);
    } catch (err) {
      setRows([]);
      setError(apiError(err, 'Failed to load the checklist.'));
    }
  }, [termId]);

  useEffect(() => {
    if (!ready) return;
    setLoading(true);
    load().finally(() => setLoading(false));
  }, [ready, load]);

  const view = async (row: ChecklistRow) => {
    try {
      const blob = await getReceiptPhoto(row.payment_id!);
      setPhoto({ url: URL.createObjectURL(blob), number: row.receipt_number! });
    } catch (err) {
      setError(apiError(err, 'Could not open the receipt.'));
    }
  };
  const closePhoto = () => {
    if (photo) URL.revokeObjectURL(photo.url);
    setPhoto(null);
  };

  const unfinished = rows.filter((r) => !r.complete);
  const shown = showAll ? rows : unfinished;

  return (
    <div className="space-y-6">
      <PageHeader icon={ClipboardCheck} title="Payment Checklist" description="What each payment still needs before it is finished" />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <TermPicker terms={terms} value={termId} onChange={setTermId} />
        <div className="flex gap-1 rounded-lg bg-muted p-1" role="group" aria-label="Filter payments">
          {([[false, `Unfinished (${unfinished.length})`], [true, `All (${rows.length})`]] as const).map(([value, label]) => (
            <button
              key={label}
              type="button"
              aria-pressed={showAll === value}
              onClick={() => setShowAll(value)}
              className={cn('rounded-md px-3 py-1 text-sm font-medium transition-colors', showAll === value ? 'bg-background shadow-sm' : 'text-muted-foreground hover:text-foreground')}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <ErrorNote>{termError ?? error}</ErrorNote>

      {loading ? (
        <LoadingState />
      ) : shown.length === 0 ? (
        !error && (
          <EmptyState
            icon={ClipboardCheck}
            title={rows.length ? 'Everything is finished' : 'No payments yet'}
            description={rows.length ? 'Every payment this term is verified, assigned and receipted.' : 'Payments show here once money comes in for the chosen term.'}
          />
        )
      ) : (
        <ul className="space-y-3">
          {shown.map((row) => (
            <li key={row.transaction_id}>
              <Card>
                <CardContent className="space-y-3 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-semibold break-words">{row.student_name ?? 'No student yet'}</p>
                      <p className="text-sm text-muted-foreground break-words">
                        {row.date}{row.class_code ? ` · ${row.class_code}` : ''} · {row.description}
                      </p>
                    </div>
                    <p className="text-lg font-semibold tabular-nums">{money(row.amount)}</p>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap gap-1.5">
                      <Mark done={row.verified} label="Verified in account" />
                      <Mark done={row.payment_id !== null} label="Student assigned" />
                      <Mark done={row.receipt_number !== null} label="Receipt uploaded" />
                    </div>
                    <div className="flex gap-2">
                      {row.payment_id === null ? (
                        <Button asChild size="sm" variant="outline"><Link to="/enrollment/classes">Assign a student</Link></Button>
                      ) : row.receipt_number === null ? (
                        <Button size="sm" onClick={() => setUploading(row)}>Upload receipt</Button>
                      ) : (
                        <>
                          <Button size="sm" variant="ghost" onClick={() => view(row)}>Receipt {row.receipt_number}</Button>
                          <Button size="sm" variant="outline" onClick={() => setUploading(row)}>Replace receipt</Button>
                        </>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}

      {uploading && (
        <ReceiptDialog row={uploading} onClose={() => setUploading(null)} onSaved={() => { setUploading(null); load(); }} />
      )}
      {photo && (
        <Dialog open onOpenChange={(open) => { if (!open) closePhoto(); }}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Receipt {photo.number}</DialogTitle>
              <DialogDescription>The uploaded photo</DialogDescription>
            </DialogHeader>
            <img src={photo.url} alt={`Receipt ${photo.number}`} className="max-h-[70vh] w-full object-contain" />
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}
