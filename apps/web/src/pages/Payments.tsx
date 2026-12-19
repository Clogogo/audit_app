import { useCallback, useEffect, useState } from 'react';
import { GraduationCap, Pencil, Plus, Trash2, User, Wallet } from 'lucide-react';
import { deleteCharge, listCharges, listClasses, listEnrollmentsForTerm, listPaymentTypes, updatePaymentType } from '../api/client';
import type { Charge, Class, EnrollmentForTerm, PaymentTypeOut } from '../api/types';
import { cn } from '../lib/utils';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { ChargeDialog } from '../components/enrollment/ChargeDialog';
import { ErrorNote, Progress, TermPicker, apiError, money, useTerms } from '../components/enrollment/shared';
import { EmptyState, LoadingState, PageHeader, SearchBar } from '../components/shared';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';

const FILTERS = [['all', 'All'], ['class', 'Classes'], ['student', 'Students']] as const;

export function Payments() {
  const { terms, term, termId, setTermId, termError } = useTerms();
  const [charges, setCharges] = useState<Charge[]>([]);
  const [classes, setClasses] = useState<Class[]>([]);
  const [types, setTypes] = useState<PaymentTypeOut[]>([]);
  const [roster, setRoster] = useState<EnrollmentForTerm[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<(typeof FILTERS)[number][0]>('all');
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState<Charge | 'new' | null>(null);
  const [deleting, setDeleting] = useState<Charge | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

  // saved names don't depend on the term, so they load on their own
  const loadTypes = useCallback(
    () => listPaymentTypes().then(setTypes).catch((err) => setError(apiError(err, 'Failed to load payment names.'))),
    [],
  );
  useEffect(() => { loadTypes(); }, [loadTypes]);

  const load = useCallback(async () => {
    if (!termId) { setCharges([]); setRoster([]); return; }
    try {
      const [ch, cl, ro] = await Promise.all([listCharges(termId), listClasses(), listEnrollmentsForTerm(termId)]);
      setCharges(ch); setClasses(cl); setRoster(ro); setError(null);
    } catch (err) {
      setError(apiError(err, 'Failed to load payments.'));
    }
  }, [termId]);

  useEffect(() => {
    setLoading(true);
    load().finally(() => setLoading(false));
  }, [load]);

  // one saved name can sit behind several cards, so their ticks move together
  const setActive = async (type: PaymentTypeOut, is_active: boolean) => {
    try {
      await updatePaymentType(type.id, { label: type.label, is_active });
      await loadTypes();
    } catch (err) {
      setError(apiError(err, 'Could not update the payment.'));
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setDeleteBusy(true);
    try {
      await deleteCharge(deleting.id);
      await load();
    } catch (err) {
      setError(apiError(err, 'Could not delete the payment.'));
    } finally {
      setDeleteBusy(false);
      setDeleting(null);
    }
  };

  const shown = charges.filter((c) =>
    (filter === 'all' || (filter === 'class' ? c.class_code : c.student_id)) &&
    `${c.name} ${c.target_name}`.toLowerCase().includes(search.toLowerCase()),
  );
  const expected = charges.reduce((sum, c) => sum + c.expected, 0);
  const collected = charges.reduce((sum, c) => sum + c.collected, 0);

  return (
    <div className="space-y-6">
      <PageHeader
        icon={Wallet}
        title="Payments"
        description="Fees owed by a whole class or a single student"
        action={term && { label: 'New payment', icon: Plus, onClick: () => setEditing('new') }}
      />
      <TermPicker terms={terms} value={termId} onChange={setTermId} />
      <ErrorNote>{termError ?? error}</ErrorNote>

      {term && (
        <dl className="grid gap-3 sm:grid-cols-3">
          {([['Expected', expected], ['Collected', collected], ['Outstanding', Math.max(expected - collected, 0)]] as const).map(([label, value]) => (
            <Card key={label}>
              <CardContent className="p-4">
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums">{money(value)}</dd>
              </CardContent>
            </Card>
          ))}
        </dl>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-1 rounded-lg bg-muted p-1" role="group" aria-label="Filter payments">
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={filter === value}
              onClick={() => setFilter(value)}
              className={cn('rounded-md px-3 py-1 text-sm font-medium transition-colors', filter === value ? 'bg-background shadow-sm' : 'text-muted-foreground hover:text-foreground')}
            >
              {label}
            </button>
          ))}
        </div>
        <SearchBar value={search} onChange={setSearch} placeholder="Search payments…" />
      </div>

      {loading ? (
        <LoadingState />
      ) : shown.length === 0 ? (
        <EmptyState
          icon={Wallet}
          title={charges.length ? 'No matching payments' : 'No payments yet'}
          description={charges.length ? 'Try a different search or filter.' : 'Create a payment for a class or a student to start tracking what is owed.'}
        />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {shown.map((c) => {
            const total = c.expected;
            const Icon = c.class_code ? GraduationCap : User;
            const type = types.find((t) => t.key === c.payment_type);
            return (
              <li key={c.id}>
                <Card className="h-full">
                  <CardContent className="space-y-3 p-4">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h2 className="truncate font-semibold">{c.name}</h2>
                        <p className="mt-1 flex items-center gap-1.5 text-sm text-muted-foreground">
                          <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span className="truncate">{c.target_name}</span>
                        </p>
                      </div>
                      <div className="flex shrink-0">
                        <Button size="icon" variant="ghost" aria-label={`Edit ${c.name}, ${c.target_name}`} onClick={() => setEditing(c)}>
                          <Pencil className="h-3.5 w-3.5" />
                        </Button>
                        <Button size="icon" variant="ghost" aria-label={`Delete ${c.name}, ${c.target_name}`} onClick={() => setDeleting(c)}>
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="text-xl font-semibold tabular-nums">{money(c.amount)}</span>
                      {type && (
                        <label className="flex items-center gap-1.5 text-xs text-muted-foreground" title="Offer this name when creating a payment">
                          <input
                            type="checkbox"
                            aria-label={`${c.name}, ${c.target_name} is active`}
                            checked={type.is_active}
                            onChange={(e) => setActive(type, e.target.checked)}
                          />
                          Active
                        </label>
                      )}
                    </div>
                    <Progress value={c.collected} max={total} label={`Collected for ${c.name}`} />
                    <p className="text-xs text-muted-foreground tabular-nums">
                      {money(c.collected)} of {money(total)} collected · {c.student_count} {c.student_count === 1 ? 'student' : 'students'}
                    </p>
                  </CardContent>
                </Card>
              </li>
            );
          })}
        </ul>
      )}

      {editing && term && (
        <ChargeDialog
          term={term}
          classes={classes}
          students={roster}
          types={types}
          charge={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(); loadTypes(); }}
        />
      )}
      <ConfirmDialog
        open={!!deleting}
        title="Delete payment?"
        description={deleting ? `${deleting.name} will be removed for ${deleting.target_name}.` : ''}
        confirmLabel="Delete"
        loading={deleteBusy}
        loadingLabel="Deleting…"
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
