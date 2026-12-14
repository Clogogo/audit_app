import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { updatePaymentType } from '../api/client';
import { Payments } from './Payments';

vi.mock('../api/client', () => ({
  getTerms: vi.fn(async () => [{ id: 1, name: 'First Term', start_date: '2026-09-01', end_date: '2026-12-31', term_number: 1, academic_year: 2026 }]),
  listClasses: vi.fn(async () => []),
  listEnrollmentsForTerm: vi.fn(async () => []),
  listCharges: vi.fn(async () => [{
    id: 1, name: 'School Fee', amount: 100, payment_type: 'school_fee', term_id: 1,
    class_code: 'PS', student_id: null, target_name: 'Pre-School', student_count: 2, collected: 0, expected: 200, removable: true,
  }]),
  listPaymentTypes: vi.fn(async () => [
    { id: 9, key: 'school_fee', label: 'Termly Fees', is_active: true, used_names: ['School Fee'] },
    { id: 10, key: 'pre_school', label: 'Pre School', is_active: true, used_names: [] },
  ]),
  updatePaymentType: vi.fn(async () => ({})),
  deleteCharge: vi.fn(),
}));

describe('Payments page', () => {
  it('is one list of cards, each with its own Active tick', async () => {
    render(<MemoryRouter><Payments /></MemoryRouter>);
    const tick = await screen.findByRole('checkbox', { name: 'School Fee, Pre-School is active' }) as HTMLInputElement;

    expect(tick.checked).toBe(true);
    expect(screen.queryByText('Payment names')).toBeNull();
    expect(screen.queryByText('Pre School')).toBeNull();
    expect(screen.queryByText('Termly Fees')).toBeNull();
    fireEvent.click(tick);
    await waitFor(() => expect(updatePaymentType).toHaveBeenCalledWith(9, { label: 'Termly Fees', is_active: false }));
  });
});
