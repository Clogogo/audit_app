import { useEffect, useMemo, useState } from 'react';
import { Printer } from 'lucide-react';
import { getStudentStatement } from '../../api/client';
import type { StudentStatement } from '../../api/types';
import { Button } from '../ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '../ui/dialog';
import { money } from './shared';

export function StudentStatementDialog({ studentId, studentName, onClose }: {
  studentId: number;
  studentName: string;
  onClose: () => void;
}) {
  const [statement, setStatement] = useState<StudentStatement | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    getStudentStatement(studentId).then((data) => {
      if (active) setStatement(data);
    }).catch(() => {
      if (active) setError('Could not load this statement. Please try again.');
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [studentId]);

  const { totals, closing } = useMemo(() => {
    const lines = statement?.lines ?? [];
    let balance = 0;
    let debit = 0;
    let credit = 0;
    const balances = lines.map((line) => {
      debit += line.debit;
      credit += line.credit;
      balance += line.debit - line.credit;
      return balance;
    });
    return { totals: { debit, credit }, closing: balances };
  }, [statement]);

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="soa-print-root max-h-[90vh] max-w-5xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Statement of Account</DialogTitle>
          <DialogDescription>{statement?.student_name ?? studentName} · All terms · Shared family payments show this student’s allocated share</DialogDescription>
        </DialogHeader>
        {loading ? <p className="py-8 text-center text-sm text-muted-foreground">Loading statement…</p> : error ? (
          <p role="alert" className="py-8 text-center text-sm text-destructive">{error}</p>
        ) : (
          <>
            <div className="grid gap-3 rounded-lg border p-4 text-sm sm:grid-cols-3">
              <div><p className="text-muted-foreground">Total charges</p><p className="font-semibold tabular-nums">{money(totals.debit)}</p></div>
              <div><p className="text-muted-foreground">Payments credited</p><p className="font-semibold tabular-nums">{money(totals.credit)}</p></div>
              <div><p className="text-muted-foreground">Balance</p><p className="font-semibold tabular-nums">{money(closing.at(-1) ?? 0)}</p></div>
            </div>
            {(statement?.lines.length ?? 0) === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">No charges or payments have been recorded.</p>
            ) : (
              <div className="overflow-x-auto rounded-lg border">
                <table className="w-full min-w-[720px] text-left text-sm">
                  <thead className="bg-muted/60 text-xs text-muted-foreground">
                    <tr>
                      <th className="px-3 py-2">Date</th><th className="px-3 py-2">Term</th>
                      <th className="px-3 py-2">Description</th><th className="px-3 py-2">Reference</th>
                      <th className="px-3 py-2 text-right">Charge</th><th className="px-3 py-2 text-right">Payment</th>
                      <th className="px-3 py-2 text-right">Balance</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {statement?.lines.map((line, index) => (
                      <tr key={line.id}>
                        <td className="whitespace-nowrap px-3 py-2">{new Date(`${line.date}T00:00:00`).toLocaleDateString()}</td>
                        <td className="px-3 py-2">{line.term}</td>
                        <td className="px-3 py-2">
                          <div>{line.description}</div>
                          {line.credit > 0 && <div className="text-xs text-muted-foreground">{line.bank_confirmed ? 'Bank matched' : line.match_method ? `Payment · ${line.match_method.replace(/_/g, ' ')}` : 'Payment'}</div>}
                          {line.allocation && <div className="text-xs text-muted-foreground">{line.allocation}</div>}
                        </td>
                        <td className="px-3 py-2 font-mono text-xs">{line.reference ?? '—'}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{line.debit ? money(line.debit) : '—'}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{line.credit ? money(line.credit) : '—'}</td>
                        <td className="px-3 py-2 text-right font-medium tabular-nums">{money(closing[index])}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot className="border-t bg-muted/40 font-semibold">
                    <tr><td className="px-3 py-2" colSpan={4}>Totals</td><td className="px-3 py-2 text-right tabular-nums">{money(totals.debit)}</td><td className="px-3 py-2 text-right tabular-nums">{money(totals.credit)}</td><td className="px-3 py-2 text-right tabular-nums">{money(closing.at(-1) ?? 0)}</td></tr>
                  </tfoot>
                </table>
              </div>
            )}
          </>
        )}
        <div className="soa-no-print flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>Close</Button>
          <Button onClick={() => window.print()} disabled={loading || !!error || !statement}>
            <Printer className="h-4 w-4" /> Print / Save PDF
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
