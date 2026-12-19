import { useState, useMemo } from 'react';
import { CalendarClock, ChevronLeft, ChevronRight, AlertCircle, Clock, CheckCircle2, Info, X } from 'lucide-react';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { cn } from '../lib/utils';

// ── Types ─────────────────────────────────────────────────────────────────────

type TaxType = 'CIT' | 'PAYE' | 'VAT' | 'WHT' | 'Pension' | 'NSITF' | 'ITF' | 'CAC' | 'EDT';

interface TaxEvent {
  id: string;
  taxType: TaxType;
  label: string;
  day: number;
  month: number;
  frequency: 'monthly' | 'annual';
  description: string;
  authority: string;
  rate: string;
  penaltyNote: string;
}

// ── Colours ───────────────────────────────────────────────────────────────────

const TYPE_PILL: Record<TaxType, string> = {
  CIT:     'bg-purple-500 text-white',
  PAYE:    'bg-blue-500 text-white',
  VAT:     'bg-indigo-500 text-white',
  WHT:     'bg-cyan-600 text-white',
  Pension: 'bg-green-500 text-white',
  NSITF:   'bg-teal-500 text-white',
  ITF:     'bg-orange-500 text-white',
  CAC:     'bg-amber-500 text-white',
  EDT:     'bg-pink-500 text-white',
};

const TYPE_BADGE: Record<TaxType, string> = {
  CIT:     'bg-purple-100 text-purple-800 border-purple-300',
  PAYE:    'bg-blue-100 text-blue-800 border-blue-300',
  VAT:     'bg-indigo-100 text-indigo-800 border-indigo-300',
  WHT:     'bg-cyan-100 text-cyan-700 border-cyan-300',
  Pension: 'bg-green-100 text-green-800 border-green-300',
  NSITF:   'bg-teal-100 text-teal-800 border-teal-300',
  ITF:     'bg-orange-100 text-orange-800 border-orange-300',
  CAC:     'bg-amber-100 text-amber-800 border-amber-300',
  EDT:     'bg-pink-100 text-pink-800 border-pink-300',
};

// ── Event definitions (Dec 31 year-end) ───────────────────────────────────────

function monthlyEvent(
  taxType: TaxType, day: number, month: number,
  label: string, description: string,
  authority: string, rate: string, penaltyNote: string,
): TaxEvent {
  return {
    id: `${taxType}-m${month}`,
    taxType, label, day, month,
    frequency: 'monthly',
    description, authority, rate, penaltyNote,
  };
}

function annualEvent(
  taxType: TaxType, day: number, month: number,
  label: string, description: string,
  authority: string, rate: string, penaltyNote: string,
): TaxEvent {
  return {
    id: `${taxType}-annual`,
    taxType, label, day, month,
    frequency: 'annual',
    description, authority, rate, penaltyNote,
  };
}

// Build all 12 months × recurring events + annual events
function buildAllEvents(): TaxEvent[] {
  const events: TaxEvent[] = [];

  for (let m = 1; m <= 12; m++) {
    // For monthly taxes the "for month X" text means they cover the PRIOR month's activity
    events.push(monthlyEvent('PAYE',    10, m, `PAYE — Remittance`,
      `Remit PAYE deductions from employee salaries for the prior month to FIRS by the 10th.`,
      'FIRS', 'Progressive 7%–24% of taxable income',
      '10% penalty on unpaid amount + 5% monthly interest.'));

    events.push(monthlyEvent('VAT',     21, m, `VAT — Filing & Remittance`,
      `File VAT returns and remit 7.5% VAT collected in the prior month to FIRS via e-platform.`,
      'FIRS', '7.5% of taxable supplies',
      '5% penalty on unpaid VAT + 2% monthly interest.'));

    events.push(monthlyEvent('WHT',     21, m, `WHT — Remittance`,
      `Remit Withholding Tax deducted from vendors, contractors, and service providers.`,
      'FIRS', '5%–10% depending on payment type',
      '10% penalty on outstanding WHT + 5% monthly interest.'));

    events.push(monthlyEvent('Pension', 28, m, `Pension — PENCOM Contribution`,
      `Remit employer (10%) + employee (8%) pension contributions to your Pension Fund Administrator.`,
      'PENCOM / PFA', '18% of monthly emoluments',
      '2% monthly penalty on outstanding contributions.'));

    events.push(monthlyEvent('NSITF',   28, m, `NSITF — Monthly Levy`,
      `Remit 1% of total monthly payroll as Nigeria Social Insurance Trust Fund levy.`,
      'NSITF', '1% of monthly payroll',
      '2% per month on outstanding levy.'));
  }

  // Annual deadlines (Dec 31 year-end)
  events.push(annualEvent('ITF', 28, 2, 'ITF — Annual Levy',
    'Pay 1% of annual gross payroll as Industrial Training Fund levy. Due within 60 days of year-end.',
    'ITFC', '1% of annual payroll',
    '5% penalty per annum + potential prosecution.'));

  events.push(annualEvent('CAC', 31, 3, 'CAC — Annual Return',
    'File Annual Return with the Corporate Affairs Commission within 42 days of your AGM.',
    'CAC', 'Filing fee ₦3,000+',
    '₦10,000 fine per year of default. Directors may be personally liable.'));

  events.push(annualEvent('CIT', 30, 6, 'CIT — Self-Assessment Return',
    'File Company Income Tax self-assessment return and pay CIT liability. Due 6 months after year-end.',
    'FIRS', '0% / 20% / 30% of chargeable profit',
    '10% penalty + 5% per annum interest. Late filing: ₦25,000 (1st month) + ₦5,000/month thereafter.'));

  events.push(annualEvent('EDT', 30, 6, 'EDT — Education Development Tax',
    'Pay Education Development Tax at 0.5% of assessable profits. Filed alongside CIT return.',
    'FIRS', '0.5% of assessable profit',
    'Same penalties as CIT — 10% + interest.'));

  return events;
}

const ALL_EVENTS = buildAllEvents();

// ── Helpers ───────────────────────────────────────────────────────────────────

type Status = 'today' | 'overdue' | 'due-soon' | 'upcoming' | 'past';

function eventStatus(year: number, month: number, day: number, today: Date): Status {
  const dl = new Date(year, month - 1, day);
  const todayMid = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const diff = Math.ceil((dl.getTime() - todayMid.getTime()) / 86_400_000);
  if (diff === 0) return 'today';
  if (diff < 0)  return 'past';
  if (diff <= 7) return 'due-soon';
  if (diff <= 30) return 'upcoming';
  return 'upcoming';
}

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const MONTH_NAMES  = ['January','February','March','April','May','June',
                      'July','August','September','October','November','December'];

const TAX_TYPES: TaxType[] = ['CIT', 'PAYE', 'VAT', 'WHT', 'Pension', 'NSITF', 'ITF', 'CAC', 'EDT'];
const QUARTERS = [0, 1, 2, 3].map((q) => ({ name: `Q${q + 1}`, months: [1, 2, 3].map((i) => q * 3 + i) }));

interface Selection { month: number; day: number; events: TaxEvent[] }

interface MonthCardProps {
  year: number;
  month: number;
  events: TaxEvent[];
  today: Date;
  selectedDay: number | null;
  onSelect: (day: number, events: TaxEvent[]) => void;
}

function MonthCard({ year, month, events, today, selectedDay, onSelect }: MonthCardProps) {
  const byDay = new Map<number, TaxEvent[]>();
  for (const e of events) byDay.set(e.day, [...(byDay.get(e.day) ?? []), e]);
  const daysInMonth = new Date(year, month, 0).getDate();
  const blanks = (new Date(year, month - 1, 1).getDay() + 6) % 7;
  const isToday = (d: number) => d === today.getDate() && month === today.getMonth() + 1 && year === today.getFullYear();

  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <h2 className="text-center font-semibold">{MONTH_NAMES[month - 1]} {year}</h2>
        <div className="grid grid-cols-7 gap-1 text-center text-sm tabular-nums">
          {WEEKDAYS.map((w) => <span key={w} className="text-xs text-muted-foreground">{w}</span>)}
          {Array.from({ length: blanks }, (_, i) => <span key={`blank-${i}`} />)}
          {Array.from({ length: daysInMonth }, (_, i) => i + 1).map((d) => {
            const dayEvents = byDay.get(d);
            const todayMark = isToday(d) && 'underline decoration-2 underline-offset-4';
            if (!dayEvents) {
              return <span key={d} aria-current={isToday(d) ? 'date' : undefined} className={cn('rounded-md py-1', todayMark)}>{d}</span>;
            }
            const types = dayEvents.map((e) => e.taxType).join(', ');
            return (
              <button
                key={d}
                type="button"
                title={types}
                aria-label={`${MONTH_NAMES[month - 1]} ${d}: ${types}`}
                aria-current={isToday(d) ? 'date' : undefined}
                onClick={() => onSelect(d, dayEvents)}
                className={cn(
                  'rounded-md py-1 transition-opacity hover:opacity-80',
                  TYPE_PILL[dayEvents[0].taxType],
                  dayEvents.length > 1 && 'font-bold ring-2 ring-inset ring-foreground',
                  selectedDay === d && 'outline outline-2 outline-offset-1 outline-primary',
                  todayMark,
                )}
              >
                {d}
              </button>
            );
          })}
        </div>
        <ul className="space-y-1 text-xs">
          {[...byDay].sort(([a], [b]) => a - b).map(([d, evs]) => (
            <li key={d} className="flex gap-2">
              <span className="w-5 shrink-0 font-semibold tabular-nums">{d}</span>
              <span>{evs.map((e) => e.taxType).join(' · ')}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

// ── Component ─────────────────────────────────────────────────────────────────

export function TaxCalendar() {
  const today = useMemo(() => new Date(), []);

  const [viewYear, setViewYear] = useState(today.getFullYear());
  const [quarter, setQuarter] = useState(Math.floor(today.getMonth() / 3));
  const [selected, setSelected] = useState<Selection | null>(null);
  const [filterType, setFilterType] = useState<TaxType | 'ALL'>('ALL');

  const visible = useMemo(
    () => ALL_EVENTS.filter((e) => filterType === 'ALL' || e.taxType === filterType),
    [filterType],
  );

  const changeYear = (delta: number) => { setViewYear((y) => y + delta); setSelected(null); };
  const pickQuarter = (i: number) => { setQuarter(i); setSelected(null); };
  const pickFilter = (t: TaxType) => { setFilterType(filterType === t ? 'ALL' : t); setSelected(null); };

  // Upcoming (next 30 days)
  const upcoming = useMemo(() => {
    const end = new Date(today); end.setDate(end.getDate() + 30);
    return ALL_EVENTS
      .map(e => {
        const dl = new Date(viewYear, e.month - 1, e.day);
        const status = eventStatus(viewYear, e.month, e.day, today);
        return { ...e, deadline: dl, status };
      })
      .filter(e => e.deadline >= today && e.deadline <= end)
      .sort((a, b) => a.deadline.getTime() - b.deadline.getTime())
      .slice(0, 6);
  }, [viewYear, today]);

  return (
    <div className="space-y-6">
      {/* Page header */}
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold">
          <CalendarClock className="h-6 w-6 text-primary" />
          Tax Calendar
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Nigerian tax filing deadlines — Dec 31 financial year-end
        </p>
      </div>

      {/* Upcoming strip */}
      {upcoming.length > 0 && (
        <Card className="border-amber-200 bg-amber-50/40">
          <CardContent className="pt-3 pb-3">
            <p className="text-xs font-semibold text-amber-800 mb-2 flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5" /> Next 30 days
            </p>
            <div className="flex flex-wrap gap-2">
              {upcoming.map(e => (
                <button
                  key={e.id}
                  type="button"
                  onClick={() => {
                    setQuarter(Math.floor((e.month - 1) / 3));
                    setSelected({ month: e.month, day: e.day, events: ALL_EVENTS.filter(x => x.month === e.month && x.day === e.day) });
                  }}
                  className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-opacity hover:opacity-80 ${TYPE_BADGE[e.taxType]}`}
                >
                  <span>{e.taxType}</span>
                  <span className="opacity-60">·</span>
                  <span>{e.deadline.toLocaleDateString('en-NG',{day:'numeric',month:'short'})}</span>
                  {e.status === 'due-soon' && <span className="ml-0.5 text-amber-600 font-bold">!</span>}
                </button>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Quarter + year */}
      <div className="flex flex-wrap items-center gap-2">
        {QUARTERS.map((q, i) => (
          <Button key={q.name} variant={i === quarter ? 'default' : 'outline'} aria-pressed={i === quarter} onClick={() => pickQuarter(i)}>
            {q.name}
          </Button>
        ))}
        <div className="ml-auto flex items-center gap-1">
          <Button variant="outline" size="icon" aria-label="Previous year" onClick={() => changeYear(-1)}><ChevronLeft className="h-4 w-4" /></Button>
          <span className="w-12 text-center text-sm font-semibold tabular-nums">{viewYear}</span>
          <Button variant="outline" size="icon" aria-label="Next year" onClick={() => changeYear(1)}><ChevronRight className="h-4 w-4" /></Button>
        </div>
      </div>

      {/* Legend (click a tax to show only that one) */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {TAX_TYPES.map((t) => (
          <button
            key={t}
            type="button"
            aria-pressed={filterType === t}
            onClick={() => pickFilter(t)}
            className={cn('rounded-md px-2 py-1 font-medium transition-opacity', TYPE_PILL[t], filterType !== 'ALL' && filterType !== t && 'opacity-40')}
          >
            {t}
          </button>
        ))}
        <span className="rounded-md px-2 py-1 font-bold ring-2 ring-inset ring-foreground">Several due</span>
        <span className="text-muted-foreground">Click a day for details</span>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {QUARTERS[quarter].months.map((m) => (
          <MonthCard
            key={m}
            year={viewYear}
            month={m}
            events={visible.filter((e) => e.month === m)}
            today={today}
            selectedDay={selected?.month === m ? selected.day : null}
            onSelect={(day, events) => setSelected(selected?.month === m && selected.day === day ? null : { month: m, day, events })}
          />
        ))}
      </div>

      {/* Selected day detail panel */}
      {selected && selected.events.length > 0 && (
        <Card className="border-primary/30">
          <CardHeader className="pb-2 pt-4 flex flex-row items-center justify-between">
            <CardTitle className="text-sm font-semibold">
              {MONTH_NAMES[selected.month - 1]} {selected.day}, {viewYear}
              <span className="ml-2 text-xs text-muted-foreground font-normal">
                — {selected.events.length} deadline{selected.events.length > 1 ? 's' : ''}
              </span>
            </CardTitle>
            <button type="button" aria-label="Close detail panel" onClick={() => setSelected(null)} className="rounded p-1 hover:bg-accent">
              <X className="h-4 w-4 text-muted-foreground" />
            </button>
          </CardHeader>
          <CardContent className="space-y-3 pb-4">
            {selected.events.map(ev => {
              const status = eventStatus(viewYear, ev.month, ev.day, today);
              const dl = new Date(viewYear, ev.month - 1, ev.day);
              const diffDays = Math.ceil((dl.getTime() - new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime()) / 86_400_000);

              const statusBadge =
                status === 'today'    ? <span className="flex items-center gap-1 text-xs font-bold text-red-600"><AlertCircle className="h-3 w-3"/>Due Today</span>  :
                status === 'due-soon' ? <span className="flex items-center gap-1 text-xs font-bold text-amber-600"><Clock className="h-3 w-3"/>Due in {diffDays}d</span> :
                status === 'past'     ? <span className="flex items-center gap-1 text-xs text-muted-foreground"><CheckCircle2 className="h-3 w-3"/>{Math.abs(diffDays)}d ago</span> :
                                        <span className="flex items-center gap-1 text-xs text-blue-600"><Info className="h-3 w-3"/>In {diffDays} days</span>;

              return (
                <div key={ev.id} className={`rounded-lg border p-3 ${status === 'past' ? 'opacity-60' : ''}`}>
                  <div className="flex items-start gap-2.5">
                    <span className={`shrink-0 rounded px-2 py-0.5 text-xs font-bold border ${TYPE_BADGE[ev.taxType]}`}>
                      {ev.taxType}
                    </span>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className="font-semibold text-sm">{ev.label}</span>
                        {statusBadge}
                      </div>
                      <p className="text-xs text-muted-foreground mt-1">{ev.description}</p>
                      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                        <span className="text-muted-foreground">🏛 <strong>Authority:</strong> {ev.authority}</span>
                        <span className="text-muted-foreground">📊 <strong>Rate:</strong> {ev.rate}</span>
                        <span className={`${ev.frequency === 'monthly' ? 'text-blue-600' : 'text-purple-600'}`}>
                          {ev.frequency === 'monthly' ? '↻ Monthly' : '📆 Annual'}
                        </span>
                      </div>
                      <details className="mt-2">
                        <summary className="text-xs text-muted-foreground cursor-pointer hover:text-foreground select-none">
                          ⚠ Penalty for late filing
                        </summary>
                        <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-1 mt-1">
                          {ev.penaltyNote}
                        </p>
                      </details>
                    </div>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}

      {/* Quick reference table */}
      <Card>
        <CardHeader className="pb-2 pt-4">
          <CardTitle className="text-sm flex items-center gap-2">
            <Info className="h-4 w-4 text-muted-foreground" />
            Quick Reference — Annual Tax Obligations (Dec 31 Year-End)
          </CardTitle>
        </CardHeader>
        <CardContent className="pb-4">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-muted-foreground">
                  <th className="py-2 pr-4 text-left font-semibold">Tax</th>
                  <th className="py-2 pr-4 text-left font-semibold">Frequency</th>
                  <th className="py-2 pr-4 text-left font-semibold">Deadline</th>
                  <th className="py-2 pr-4 text-left font-semibold">Authority</th>
                  <th className="py-2 text-left font-semibold">Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {[
                  { t:'CIT',     freq:'Annual',  due:'June 30',               auth:'FIRS',   rate:'0% / 20% / 30% of profit' },
                  { t:'EDT',     freq:'Annual',  due:'June 30',               auth:'FIRS',   rate:'0.5% of assessable profit' },
                  { t:'PAYE',    freq:'Monthly', due:'10th of following month',auth:'FIRS',  rate:'Progressive 7%–24%' },
                  { t:'VAT',     freq:'Monthly', due:'21st of following month',auth:'FIRS',  rate:'7.5% of taxable supplies' },
                  { t:'WHT',     freq:'Monthly', due:'21st of following month',auth:'FIRS',  rate:'5%–10% on payments' },
                  { t:'Pension', freq:'Monthly', due:'28th of month',          auth:'PENCOM', rate:'18% of emoluments' },
                  { t:'NSITF',   freq:'Monthly', due:'28th of month',          auth:'NSITF',  rate:'1% of monthly payroll' },
                  { t:'ITF',     freq:'Annual',  due:'Feb 28',                 auth:'ITFC',   rate:'1% of annual payroll' },
                  { t:'CAC',     freq:'Annual',  due:'Within 42 days of AGM',  auth:'CAC',    rate:'Filing fee ₦3,000+' },
                ].map(row => (
                  <tr key={row.t} className="hover:bg-muted/30">
                    <td className="py-2 pr-4">
                      <span className={`rounded-full px-2 py-0.5 border text-xs font-bold ${TYPE_BADGE[row.t as TaxType]}`}>
                        {row.t}
                      </span>
                    </td>
                    <td className="py-2 pr-4 text-muted-foreground">{row.freq}</td>
                    <td className="py-2 pr-4 font-medium">{row.due}</td>
                    <td className="py-2 pr-4 text-muted-foreground">{row.auth}</td>
                    <td className="py-2">{row.rate}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
