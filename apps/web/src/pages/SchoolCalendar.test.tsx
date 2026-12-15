import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SchoolCalendar } from './SchoolCalendar';
import { TERMS, dayKind, schoolDays } from '../lib/schoolCalendar';

describe('school calendar data', () => {
  it('has 65 school days in each term and 181 once holidays and mid-terms are removed', () => {
    expect(TERMS.map((t) => schoolDays(t).length)).toEqual([65, 65, 65]);
    const taught = TERMS.flatMap(schoolDays).filter((d) => dayKind(d) === 'school');
    expect(taught).toHaveLength(181);
  });

  it('classifies holidays, mid-terms, vacations and weekends', () => {
    expect(dayKind('2026-10-01')).toBe('holiday');
    expect(dayKind('2026-10-29')).toBe('midterm');
    expect(dayKind('2026-12-15')).toBe('vacation');
    expect(dayKind('2026-09-19')).toBeNull();
  });
});

describe('SchoolCalendar page', () => {
  it('opens on the term that contains today, including its vacation', () => {
    render(<SchoolCalendar today="2026-12-15" />);
    expect(screen.getByRole('button', { name: 'First Term' }).getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByRole('heading', { name: 'December 2026' })).toBeTruthy();
    expect(screen.getByText('Independence Day')).toBeTruthy();
  });

  it('switches term', () => {
    render(<SchoolCalendar today="2026-12-15" />);
    fireEvent.click(screen.getByRole('button', { name: 'Third Term' }));
    expect(screen.getByRole('heading', { name: 'August 2027' })).toBeTruthy();
    expect(screen.queryByText('Independence Day')).toBeNull();
  });

  it('falls back to the first term outside the session', () => {
    render(<SchoolCalendar today="2025-01-01" />);
    expect(screen.getByRole('button', { name: 'First Term' }).getAttribute('aria-pressed')).toBe('true');
  });
});
