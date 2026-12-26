import { useEffect, useState } from 'react';
import { listSchoolDecisions, type SchoolDecision } from '../api/client';
import { Badge } from '../components/ui/badge';
import { Card, CardContent } from '../components/ui/card';

/** The application owner's record of approved and rejected schools. */
export function SchoolDecisions() {
  const [decisions, setDecisions] = useState<SchoolDecision[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    listSchoolDecisions().then(setDecisions).catch(() => setFailed(true));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Decision History</h1>
        <p className="text-sm text-muted-foreground">Schools you approved or rejected, newest first.</p>
      </div>
      {failed && <p role="alert" className="text-sm text-destructive">Could not load the decision history. Refresh to try again.</p>}
      {!failed && decisions === null && <p className="text-sm text-muted-foreground">Loading...</p>}
      {decisions?.length === 0 && <p className="text-sm text-muted-foreground">No decisions recorded yet.</p>}
      <ul className="space-y-3">
        {decisions?.map((row) => (
          <li key={row.id}>
            <Card>
              <CardContent className="space-y-1 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="min-w-0 font-medium break-words">{row.school_name}</p>
                  <Badge variant={row.decision === 'approved' ? 'income' : 'expense'}>
                    {row.decision === 'approved' ? 'Approved' : 'Rejected'}
                  </Badge>
                </div>
                <p className="text-sm text-muted-foreground break-words">
                  Registered by <span>{row.registrant_email ?? 'unknown'}</span>
                </p>
                <p className="text-sm text-muted-foreground break-words">
                  Decided by <span>{row.decided_by}</span> · {new Date(`${row.decided_at}Z`).toLocaleString()}
                </p>
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  );
}
