import { useMemo, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { removeTransactionSplits, replaceTransactionSplits } from '../api/client';
import type { Transaction, TransactionSplitIn } from '../api/types';
import { EXPENSE_CATEGORIES, INCOME_CATEGORIES } from '../api/types';
import { formatCurrency } from '../lib/utils';
import { Button } from './ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from './ui/dialog';
import { Input } from './ui/input';
import { Label } from './ui/label';
import { CategoryCombobox } from './ui/category-combobox';

const initialLines = (tx: Transaction): TransactionSplitIn[] => {
  if (tx.split_lines?.length) return tx.split_lines.map(({ amount, category, description, vendor }) => ({ amount, category, description, vendor: vendor ?? undefined }));
  return [
    { amount: tx.amount, category: tx.category, description: tx.description },
    { amount: 0, category: tx.category, description: '' },
  ];
};

export function TransactionSplitDialog({ transaction, onClose, onSaved }: {
  transaction: Transaction;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [lines, setLines] = useState(initialLines(transaction));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const categories = transaction.type === 'income' ? INCOME_CATEGORIES : EXPENSE_CATEGORIES;
  const total = useMemo(() => Math.round(lines.reduce((sum, line) => sum + (Number(line.amount) || 0), 0) * 100) / 100, [lines]);
  const difference = Math.round((transaction.amount - total) * 100) / 100;
  const balanced = Math.round(Math.abs(difference) * 100) === 0;
  const valid = lines.length >= 2 && lines.every((line) => line.amount > 0 && line.category.trim() && line.description.trim()) && balanced;

  const updateLine = (index: number, patch: Partial<TransactionSplitIn>) =>
    setLines((current) => current.map((line, i) => i === index ? { ...line, ...patch } : line));

  const save = async () => {
    if (!valid) return;
    setSaving(true);
    setError(null);
    try {
      await replaceTransactionSplits(transaction.id, lines.map((line) => ({ ...line, amount: Number(line.amount) })));
      onSaved();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not save this split. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const unsplit = async () => {
    setSaving(true);
    setError(null);
    try {
      await removeTransactionSplits(transaction.id);
      onSaved();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not remove this split. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose(); }}>
      <DialogContent className="max-h-[90vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{transaction.split_lines?.length ? 'Edit transaction split' : 'Split transaction'}</DialogTitle>
          <DialogDescription>
            Allocate this {formatCurrency(transaction.amount, transaction.currency)} payment across categories. The bank statement still reconciles to one transaction, and the split amounts must add up exactly.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {lines.map((line, index) => (
            <section key={index} className="grid gap-3 rounded-lg border p-3 sm:grid-cols-[8rem_1fr_1.2fr_auto] sm:items-end">
              <div className="space-y-1.5">
                <Label htmlFor={`split-amount-${index}`}>Amount</Label>
                <Input id={`split-amount-${index}`} type="number" min="0.01" step="0.01" value={line.amount}
                  onChange={(event) => updateLine(index, { amount: Number(event.target.value) })} />
              </div>
              <div className="space-y-1.5">
                <Label>Category</Label>
                <CategoryCombobox value={line.category} categories={categories} onChange={(category) => updateLine(index, { category })} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor={`split-description-${index}`}>Description</Label>
                <Input id={`split-description-${index}`} value={line.description}
                  onChange={(event) => updateLine(index, { description: event.target.value })} />
              </div>
              <Button type="button" size="icon" variant="ghost" aria-label={`Remove split line ${index + 1}`}
                disabled={lines.length <= 2} onClick={() => setLines((current) => current.filter((_, i) => i !== index))}>
                <Trash2 className="h-4 w-4" />
              </Button>
            </section>
          ))}
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
            <Button type="button" variant="outline" size="sm" onClick={() => setLines((current) => [...current, { amount: 0, category: categories[0], description: transaction.description }])}>
              <Plus className="h-4 w-4" /> Add line
            </Button>
            <p className={balanced ? 'font-medium text-income' : 'font-medium text-destructive'}>
              Split total {formatCurrency(total, transaction.currency)} · {balanced ? 'Balanced' : `${formatCurrency(Math.abs(difference), transaction.currency)} ${difference > 0 ? 'remaining' : 'over'}`}
            </p>
          </div>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <p className="text-xs text-muted-foreground">
            For payroll, use Salary and Wages and include the staff member’s name in the line description. Record transfer fees as Bank Charges.
            {' '}For student fees, include the student’s payment reference so Auto-Match can find the payment.
          </p>
        </div>
        <DialogFooter>
          {transaction.split_lines?.length ? <Button type="button" variant="ghost" disabled={saving} onClick={unsplit}>Remove split</Button> : null}
          <Button type="button" variant="outline" disabled={saving} onClick={onClose}>Cancel</Button>
          <Button type="button" disabled={!valid || saving} onClick={save}>{saving ? 'Saving…' : 'Save split'}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
