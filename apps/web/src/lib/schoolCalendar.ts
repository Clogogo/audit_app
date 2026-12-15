// 2026/2027 session. Dates are ISO strings, so plain string comparison orders them.
export type DayKind = 'holiday' | 'midterm' | 'school' | 'vacation';
export type Range = readonly [start: string, end: string];

export interface CalendarTerm {
  name: string;
  halves: readonly [Range, Range];
  midterm: Range;
  vacation: Range;
}

export const SESSION = '2026/2027';

export const TERMS: readonly CalendarTerm[] = [
  {
    name: 'First Term',
    halves: [['2026-09-14', '2026-10-30'], ['2026-11-02', '2026-12-11']],
    midterm: ['2026-10-29', '2026-10-30'],
    vacation: ['2026-12-14', '2027-01-01'],
  },
  {
    name: 'Second Term',
    halves: [['2027-01-04', '2027-02-19'], ['2027-02-22', '2027-04-02']],
    midterm: ['2027-02-18', '2027-02-19'],
    vacation: ['2027-04-05', '2027-04-23'],
  },
  {
    name: 'Third Term',
    halves: [['2027-04-26', '2027-06-11'], ['2027-06-14', '2027-07-23']],
    midterm: ['2027-06-10', '2027-06-11'],
    vacation: ['2027-07-26', '2027-09-10'],
  },
];

export const HOLIDAYS: Readonly<Record<string, string>> = {
  '2026-10-01': 'Independence Day',
  '2026-12-25': 'Christmas Day',
  '2026-12-26': 'Boxing Day',
  '2027-01-01': "New Year's Day",
  '2027-03-10': 'Eid-el-Fitri',
  '2027-03-11': 'Eid-el-Fitri',
  '2027-03-26': 'Good Friday',
  '2027-03-29': 'Easter Monday',
  '2027-05-01': "Workers' Day",
  '2027-05-17': 'Eid-el-Kabir',
  '2027-05-18': 'Eid-el-Kabir',
  '2027-05-27': "Children's Day",
  '2027-06-12': 'Democracy Day',
};

// * = subject to change
export const ACTIVITIES: Readonly<Record<string, string>> = {
  '2026-09-08': 'International Literacy Day',
  '2026-09-14': 'Resumption: first term',
  '2026-10-05': "World Teachers' Day (private schools to participate)",
  '2026-10-11': 'International Day of the Girl Child',
  '2026-10-14': 'Girl Child Day observance',
  '2026-10-28': 'Open Day',
  '2026-11-10': 'World Science Day',
  '2026-12-01': 'World AIDS Day',
  '2026-12-03': 'International Day of Persons with Disabilities',
  '2026-12-11': 'First term ends',
  '2027-01-04': 'Resumption: second term',
  '2027-01-30': 'World Neglected Tropical Diseases Day',
  '2027-02-17': 'Open Day',
  '2027-02-21': 'Cultural Day*',
  '2027-02-24': 'Cultural Day celebration*',
  '2027-04-02': 'Second term ends',
  '2027-04-23': 'World Book Day',
  '2027-04-26': 'Resumption: third term',
  '2027-06-09': 'Open Day',
  '2027-06-21': 'BECE begins*',
  '2027-06-28': 'BECE ends*',
  '2027-07-15': 'World Youth Skills Day',
  '2027-07-23': 'Third term ends',
  '2027-08-09': 'Primary 6 placement into junior secondary*',
  '2027-08-28': 'Flagship school screening test*',
  '2027-09-13': 'Resumption: 2027/2028 session',
};

const toUtc = (iso: string) => new Date(`${iso}T00:00:00Z`);
export const isWeekend = (iso: string): boolean => toUtc(iso).getUTCDay() % 6 === 0;
const within = (iso: string, [start, end]: Range) => iso >= start && iso <= end;

export function daysBetween([start, end]: Range): string[] {
  const days: string[] = [];
  for (const d = toUtc(start); d <= toUtc(end); d.setUTCDate(d.getUTCDate() + 1)) {
    days.push(d.toISOString().slice(0, 10));
  }
  return days;
}

/** Weekdays in both halves of a term, holidays and mid-term included. */
export const schoolDays = (term: CalendarTerm): string[] =>
  term.halves.flatMap(daysBetween).filter((d) => !isWeekend(d));

export function dayKind(iso: string): DayKind | null {
  if (iso in HOLIDAYS) return 'holiday';
  if (isWeekend(iso)) return null;
  if (TERMS.some((t) => within(iso, t.midterm))) return 'midterm';
  if (TERMS.some((t) => t.halves.some((h) => within(iso, h)))) return 'school';
  if (TERMS.some((t) => within(iso, t.vacation))) return 'vacation';
  return null;
}

/** Index of the term (vacation included) holding the date; 0 outside the session. */
export function termIndexFor(iso: string): number {
  const i = TERMS.findIndex((t) => within(iso, [t.halves[0][0], t.vacation[1]]));
  return Math.max(i, 0);
}

/** "YYYY-MM" for each month from resumption to the end of the vacation. */
export function termMonths(term: CalendarTerm, index: number): string[] {
  const months = [...new Set(daysBetween([term.halves[0][0], term.vacation[1]]).map((d) => d.slice(0, 7)))];
  // The first term's vacation runs one day into January, which the second term shows.
  return index === 0 ? months.filter((m) => m <= '2026-12') : months;
}
