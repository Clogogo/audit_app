import { useEffect, useState } from 'react';
import { Server } from 'lucide-react';
import { getSystemLog } from '../api/client';
import type { SystemLogEntry, SystemLogLevel } from '../api/types';
import { Button } from '../components/ui/button';
import { cn } from '../lib/utils';

const FILTERS: { label: string; level?: SystemLogLevel }[] = [
  { label: 'All' },
  { label: 'Errors', level: 'ERROR' },
  { label: 'Warnings', level: 'WARNING' },
  { label: 'Activity', level: 'INFO' },
];

const PAGE_SIZE = 200; // the API's default

// The API stores UTC without a zone marker.
const formatTime = (timestamp: string) => new Date(`${timestamp}Z`).toLocaleString();

export function SystemLog() {
  const [entries, setEntries] = useState<SystemLogEntry[]>([]);
  const [level, setLevel] = useState<SystemLogLevel | undefined>();
  const [hasOlder, setHasOlder] = useState(false);
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading');

  useEffect(() => {
    let stale = false;
    setStatus('loading');
    getSystemLog({ level })
      .then((rows) => {
        if (stale) return;
        setEntries(rows);
        setHasOlder(rows.length === PAGE_SIZE);
        setStatus('ready');
      })
      .catch(() => {
        if (!stale) setStatus('failed');
      });
    return () => {
      stale = true;
    };
  }, [level]);

  const loadOlder = () =>
    getSystemLog({ level, before_id: entries[entries.length - 1].id })
      .then((rows) => {
        setEntries((shown) => [...shown, ...rows]);
        setHasOlder(rows.length === PAGE_SIZE);
      })
      .catch(() => setStatus('failed'));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold">
          <Server className="h-6 w-6 text-primary" />
          System Log
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Every request to the server and everything it logs, newest first. The last 20,000 are kept. What changed in a record is in the Audit Log.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <Button key={f.label} variant={f.level === level ? 'default' : 'outline'} aria-pressed={f.level === level} onClick={() => setLevel(f.level)}>
            {f.label}
          </Button>
        ))}
      </div>

      {status === 'loading' && <p className="py-16 text-center text-muted-foreground">Loading...</p>}
      {status === 'failed' && <p role="alert" className="py-16 text-center text-destructive">Could not load the system log.</p>}
      {status === 'ready' && entries.length === 0 && <p className="py-16 text-center text-muted-foreground">Nothing has been logged.</p>}
      {status === 'ready' && entries.length > 0 && (
        <ul className="divide-y rounded-lg border">
          {entries.map((e) => (
            <li key={e.id} className="space-y-1 px-4 py-3 text-sm">
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span
                  className={cn(
                    'rounded-md px-2 py-0.5 font-medium',
                    { INFO: 'bg-blue-100 text-blue-900', WARNING: 'bg-amber-100 text-amber-900', ERROR: 'bg-red-100 text-red-800', CRITICAL: 'bg-red-100 text-red-800' }[e.level],
                  )}
                >
                  {e.level}
                </span>
                <span>{formatTime(e.timestamp)}</span>
                <span>{e.source}</span>
              </div>
              <p className="break-words">{e.message}</p>
              {e.detail && (
                <details>
                  <summary className="cursor-pointer text-xs text-primary hover:underline">Where it happened</summary>
                  <pre className="mt-2 overflow-x-auto rounded-md bg-muted p-3 text-xs">{e.detail}</pre>
                </details>
              )}
            </li>
          ))}
        </ul>
      )}
      {status === 'ready' && hasOlder && (
        <Button variant="outline" onClick={loadOlder}>
          Load older
        </Button>
      )}
    </div>
  );
}
