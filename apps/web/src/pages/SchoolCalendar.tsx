import { useState } from 'react';
import { CalendarDays } from 'lucide-react';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';
import { cn } from '../lib/utils';
import {
  ACTIVITIES,
  HOLIDAYS,
  SESSION,
  TERMS,
  dayKind,
  daysBetween,
  termIndexFor,
  termMonths,
  type DayKind,
} from '../lib/schoolCalendar';

const KINDS: Record<DayKind, { label: string; className: string }> = {
  school: { label: 'School day', className: 'bg-blue-100 text-blue-900 dark:bg-blue-950 dark:text-blue-100' },
  holiday: { label: 'Public holiday', className: 'bg-red-700 text-white' },
  midterm: { label: 'Mid-term', className: 'bg-amber-300 text-amber-950' },
  vacation: { label: 'Vacation', className: 'bg-green-100 text-green-900 dark:bg-green-950 dark:text-green-100' },
};

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const localToday = () => new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD

function Month({ month, today }: { month: string; today: string }) {
  const [year, number] = month.split('-').map(Number);
  const first = `${month}-01`;
  const last = new Date(Date.UTC(year, number, 0)).toISOString().slice(0, 10);
  const days = daysBetween([first, last]);
  const blanks = (new Date(`${first}T00:00:00Z`).getUTCDay() + 6) % 7;
  const events = days.flatMap((d) =>
    [ACTIVITIES[d], HOLIDAYS[d]].filter(Boolean).map((what) => ({ day: d, what })),
  );
  const title = new Date(`${first}T00:00:00Z`).toLocaleDateString('en-GB', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });

  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <h2 className="text-center font-semibold">{title}</h2>
        <div className="grid grid-cols-7 gap-1 text-center text-sm tabular-nums">
          {WEEKDAYS.map((w) => (
            <span key={w} className="text-xs text-muted-foreground">{w}</span>
          ))}
          {Array.from({ length: blanks }, (_, i) => <span key={`blank-${i}`} />)}
          {days.map((d) => {
            const kind = dayKind(d);
            return (
              <span
                key={d}
                title={[kind && KINDS[kind].label, ACTIVITIES[d], HOLIDAYS[d]].filter(Boolean).join(' · ') || undefined}
                aria-current={d === today ? 'date' : undefined}
                className={cn(
                  'rounded-md py-1',
                  kind && KINDS[kind].className,
                  ACTIVITIES[d] && 'font-bold ring-2 ring-inset ring-foreground',
                  d === today && 'underline decoration-2 underline-offset-4',
                )}
              >
                {Number(d.slice(8))}
              </span>
            );
          })}
        </div>
        <ul className="space-y-1 text-xs">
          {events.map(({ day, what }) => (
            <li key={`${day}-${what}`} className="flex gap-2">
              <span className="w-5 shrink-0 font-semibold tabular-nums">{Number(day.slice(8))}</span>
              <span>{what}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

export function SchoolCalendar({ today = localToday() }: { today?: string }) {
  const [index, setIndex] = useState(() => termIndexFor(today));
  const term = TERMS[index];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold">
          <CalendarDays className="h-6 w-6 text-primary" />
          School Calendar
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {SESSION} session · 13 weeks and 65 school days per term
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {TERMS.map((t, i) => (
          <Button key={t.name} variant={i === index ? 'default' : 'outline'} aria-pressed={i === index} onClick={() => setIndex(i)}>
            {t.name}
          </Button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        {Object.values(KINDS).map(({ label, className }) => (
          <span key={label} className={cn('rounded-md px-2 py-1 font-medium', className)}>{label}</span>
        ))}
        <span className="rounded-md px-2 py-1 font-bold ring-2 ring-inset ring-foreground">Activity</span>
        <span className="text-muted-foreground">* subject to change</span>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {termMonths(term, index).map((m) => <Month key={m} month={m} today={today} />)}
      </div>
    </div>
  );
}
