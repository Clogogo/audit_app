import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi, afterEach } from 'vitest';
import { TaxCalendar } from './TaxCalendar';

describe('Tax calendar', () => {
  afterEach(() => vi.useRealTimers());

  it('shows the current quarter as month cards and opens a deadline from a day', () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(2026, 4, 15)); // May → Q2
    render(<TaxCalendar />);

    expect(screen.getByRole('button', { name: 'Q2' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('heading', { name: 'April 2026' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'June 2026' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'January 2026' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'May 10: PAYE' }));
    expect(screen.getByText('PAYE — Remittance')).toBeInTheDocument();
  });

  it('switches quarter and filters to one tax', () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(2026, 4, 15));
    render(<TaxCalendar />);

    fireEvent.click(screen.getByRole('button', { name: 'Q3' }));
    expect(screen.getByRole('heading', { name: 'July 2026' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'VAT', pressed: false }));
    expect(screen.queryByRole('button', { name: 'July 10: PAYE' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'July 21: VAT' })).toBeInTheDocument();
  });
});
