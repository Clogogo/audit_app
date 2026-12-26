import { useCallback, useEffect, useState } from 'react';
import { approveSchoolRequest, listSchoolRequests, rejectSchoolRequest, type SchoolRequest } from '../api/client';
import { confirmDialog } from '../components/AppDialogs';
import { useNotification } from '../hooks';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';

/** New schools waiting for the application owner. */
export function SchoolRequests() {
  const notify = useNotification();
  const [requests, setRequests] = useState<SchoolRequest[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(
    () => listSchoolRequests()
      .then((rows) => { setRequests(rows); setFailed(false); })
      .catch(() => setFailed(true)),
    [],
  );

  useEffect(() => { load(); }, [load]);

  const decide = async (
    request: SchoolRequest, action: (id: number) => Promise<{ message: string }>,
    question: string, confirmLabel: string, destructive: boolean,
  ) => {
    if (!(await confirmDialog(question, { title: `${confirmLabel} ${request.name}?`, confirmLabel, destructive }))) return;
    setBusyId(request.id);
    try {
      notify.success((await action(request.id)).message);
      await load();
    } catch (err: any) {
      notify.error(err.response?.data?.detail || 'Could not update the request. Please try again.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">School Requests</h1>
        <p className="text-sm text-muted-foreground">
          New schools stay inactive until you approve them. Check with the school before approving.
        </p>
      </div>
      {failed && <p role="alert" className="text-sm text-destructive">Could not load school requests. Refresh to try again.</p>}
      {!failed && requests === null && <p className="text-sm text-muted-foreground">Loading...</p>}
      {!failed && requests?.length === 0 && <p className="text-sm text-muted-foreground">No schools are waiting.</p>}
      <ul className="space-y-3">
        {requests?.map((request) => (
          <li key={request.id}>
            <Card>
              <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div className="min-w-0 space-y-1">
                  <p className="font-medium break-words">{request.name}</p>
                  <p className="text-sm text-muted-foreground break-words">
                    {request.registrant_name && <>{request.registrant_name} · </>}
                    <span>{request.registrant_email}</span>
                    {request.requested_at && <> · {new Date(`${request.requested_at}Z`).toLocaleDateString()}</>}
                  </p>
                  <Badge variant={request.email_verified ? 'income' : 'expense'}>
                    {request.email_verified ? 'Email confirmed' : 'Email not confirmed'}
                  </Badge>
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm" aria-label={`Approve ${request.name}`}
                    disabled={!request.email_verified || busyId === request.id}
                    onClick={() => decide(request, approveSchoolRequest,
                      `${request.registrant_email} becomes its administrator and can sign in.`, 'Approve', false)}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm" variant="outline" aria-label={`Reject ${request.name}`}
                    disabled={busyId === request.id}
                    onClick={() => decide(request, rejectSchoolRequest,
                      'The request and its account are deleted, and the school name becomes available again.', 'Reject', true)}
                  >
                    Reject
                  </Button>
                </div>
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  );
}
