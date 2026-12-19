import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Check, Copy, Pencil, Trash2, Undo2 } from 'lucide-react';
import { autoMatchStudentPayments, deleteFamily, linkFamilyPayment, recordFamilyPayment, undoStudentPayment } from '../api/client';
import type { Receipt } from '../api/types';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { FamilyDialog } from '../components/enrollment/FamilyDialog';
import { RecordMoneyDialog } from '../components/enrollment/RecordMoneyDialog';
import { ErrorNote, TermPicker, apiError, money, useTerms } from '../components/enrollment/shared';
import { useFamilies } from '../components/enrollment/useFamilies';
import { LoadingState } from '../components/shared';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';

/** One family: what each child owes, its payment code and the money received. */
export function FamilyDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { ready, terms, termId, setTermId, termError } = useTerms();
  const { families, balances, students, loading, error, setError, load } = useFamilies(termId, ready);
  const [editing, setEditing] = useState(false);
  const [recording, setRecording] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [undoing, setUndoing] = useState<Receipt | null>(null);
  const [copied, setCopied] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const family = families.find((f) => f.id === Number(id));
  const view = balances.find((b) => b.id === Number(id));

  const run = async (action: () => Promise<unknown>, fallback: string) => {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await action();
    } catch (err) {
      setError(apiError(err, fallback));
    } finally {
      setBusy(false);
      setDeleting(false);
      setUndoing(null);
    }
  };

  const autoMatch = () => run(async () => {
    const { matched, held_for_review: held } = await autoMatchStudentPayments();
    await load();
    setNote(`Matched ${matched} bank payment${matched !== 1 ? 's' : ''}.` +
      (held ? ` ${held} may already have been recorded by hand: check Duplicates.` : ''));
  }, 'Auto-Match failed.');

  const copy = async (reference: string) => {
    try {
      await navigator.clipboard.writeText(reference);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setError('Could not copy the account reference.');
    }
  };

  const back = (
    <Link to="/enrollment/families" className="inline-flex items-center gap-1 rounded-sm text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> All families
    </Link>
  );

  if (loading) return <LoadingState />;
  if (!family) return <div className="space-y-4">{back}<p>Family not found</p><ErrorNote>{error}</ErrorNote></div>;

  const reference = view?.payment_reference;
  return (
    <div className="space-y-6">
      {back}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{family.name}</h1>
          <p className="text-sm text-muted-foreground">
            {[family.guardian_name, family.guardian_phone].filter(Boolean).join(' · ') || 'No guardian recorded'}
          </p>
          {reference && (
            <button type="button" onClick={() => copy(reference)} aria-label={`Copy family reference ${reference}`} className="mt-1 flex items-center gap-1 rounded-sm font-mono text-sm hover:text-foreground">
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />} {reference}
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <TermPicker terms={terms} value={termId} onChange={setTermId} />
          <Button variant="outline" onClick={() => setEditing(true)}><Pencil className="h-3.5 w-3.5" /> Edit family</Button>
          <Button variant="ghost" size="icon" aria-label={`Delete ${family.name}`} onClick={() => setDeleting(true)}><Trash2 className="h-3.5 w-3.5" /></Button>
        </div>
      </div>
      <ErrorNote>{termError ?? error}</ErrorNote>
      {note && <p role="status" className="text-sm text-muted-foreground">{note}</p>}

      {view && (
        <>
          <dl className="grid gap-3 sm:grid-cols-3">
            {([['Fees this term', view.total_due], ['Paid', view.paid], ['Owing', view.owing]] as const).map(([label, value]) => (
              <Card key={label}>
                <CardContent className="p-4">
                  <dt className="text-xs text-muted-foreground">{label}</dt>
                  <dd className="mt-1 text-2xl font-semibold tabular-nums">{money(value)}</dd>
                </CardContent>
              </Card>
            ))}
          </dl>
          {view.credit > 0 && <p className="text-sm text-muted-foreground">{money(view.credit)} in credit. It goes to the next fees.</p>}

          <Card>
            <CardContent className="p-4">
              <h2 className="mb-2 text-sm font-semibold">Students, in the order they are paid (discounted students last)</h2>
              <ul className="divide-y divide-border">
                {view.members.map((m) => (
                  <li key={m.student_id} className="flex flex-wrap items-center gap-3 py-2">
                    <div className="min-w-40 flex-1">
                      <p className="text-sm font-medium">{m.student_name}</p>
                      <p className="text-xs text-muted-foreground tabular-nums">
                        {m.class_code
                          ? <><Link to={`/enrollment/classes/${m.class_code}?q=${encodeURIComponent(m.student_name)}`} className="underline">{m.class_code}</Link> · {money(m.paid)} of {money(m.total_due)} paid</>
                          : 'Not enrolled this term'}
                      </p>
                    </div>
                    {m.discounted && <Badge variant="secondary">Discount</Badge>}
                    {m.class_code && (m.owing > 0
                      ? <Badge variant="outline" className="tabular-nums">{money(m.owing)} owing</Badge>
                      : <Badge variant="income">Paid up</Badge>)}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setRecording(true)} disabled={!reference}>Record family payment</Button>
            <Button variant="outline" onClick={autoMatch} disabled={busy}>Auto-Match bank payments</Button>
          </div>

          {view.receipts.length > 0 && (
            <Card>
              <CardContent className="p-4">
                <h2 className="mb-1 text-sm font-semibold">Family money received</h2>
                <ul>
                  {view.receipts.map((r) => (
                    <li key={r.id} className="flex items-center gap-2 py-1 text-xs">
                      <span className="min-w-0 flex-1 break-words">{r.label}</span>
                      <span className="text-muted-foreground">{r.date}</span>
                      <span className="tabular-nums">{money(r.amount)}</span>
                      <Button size="sm" variant="ghost" onClick={() => setUndoing(r)} aria-label={`Undo ${money(r.amount)} for ${family.name}`}>
                        <Undo2 className="h-3.5 w-3.5" /> Undo
                      </Button>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
        </>
      )}

      {recording && view && termId !== '' && (
        <RecordMoneyDialog
          description={`For ${family.name}. This also adds an income transaction.`}
          placeholder={`${reference} ${family.name}`}
          owed={view.owing}
          record={(money, key) => recordFamilyPayment(family.id, { ...money, term_id: termId }, key)}
          link={(transaction_id) => linkFamilyPayment(family.id, { term_id: termId, transaction_id })}
          onClose={() => setRecording(false)}
          onSaved={() => { setRecording(false); load(); }}
        />
      )}
      {editing && (
        <FamilyDialog family={family} students={students} families={families}
          onClose={() => setEditing(false)} onSaved={() => { setEditing(false); load(); }} />
      )}
      <ConfirmDialog
        open={deleting}
        title="Delete this family?"
        description="The students stay. A family with money recorded can't be deleted."
        confirmLabel="Delete"
        loading={busy}
        loadingLabel="Deleting…"
        onConfirm={() => run(async () => { await deleteFamily(family.id); navigate('/enrollment/families'); }, 'Could not delete the family.')}
        onCancel={() => setDeleting(false)}
      />
      <ConfirmDialog
        open={!!undoing}
        title="Undo this money?"
        description={!undoing ? '' : undoing.match_method === 'manual'
          ? `${money(undoing.amount)} will be removed, along with its income transaction.`
          : `${money(undoing.amount)} will be unlinked from ${family.name}. The bank transaction is kept.`}
        confirmLabel="Undo"
        loading={busy}
        onConfirm={() => run(async () => { await undoStudentPayment(undoing!.id); await load(); }, 'Could not undo this record.')}
        onCancel={() => setUndoing(null)}
      />
    </div>
  );
}
