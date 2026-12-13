import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { Classes } from './Classes';

const term = { id: 1, name: 'First Term', start_date: '2026-09-01', end_date: '2026-12-31', term_number: 1, academic_year: 2026 };
const charge = { term_id: 1, payment_type: 'school_fee', class_code: null, student_id: null, target_name: '' };
const owed = (id: number, amount: number, paid = 0) => ({ id, name: `Fee ${id}`, payment_type: 'school_fee', amount, paid });

vi.mock('../api/client', () => ({
  getTerms: vi.fn(async () => [term]),
  listClasses: vi.fn(async () => [{ id: 1, code: 'P1', name: 'Primary 1', is_active: true, teacher_name: null }]),
  listPaymentTypes: vi.fn(async () => []),
  listTeachers: vi.fn(async () => []),
  listCharges: vi.fn(async () => [
    { ...charge, id: 1, name: 'School fee', amount: 10, class_code: 'P1', student_count: 1, collected: 10 },
    { ...charge, id: 2, name: 'Book fee', amount: 20, class_code: 'P1', student_count: 1, collected: 0 },
    { ...charge, id: 3, name: 'Extra fee', amount: 30, student_id: 7, student_count: 1, collected: 30 },
  ]),
  listEnrollmentsForTerm: vi.fn(async () => [{
    enrollment_id: 1, student_id: 7, student_name: 'Ada', class_code: 'P1', serial_number: 1, payment_reference: 'MLS/P1/26-101',
    charges: [owed(1, 10, 10), owed(2, 20), owed(3, 30, 30)], receipts: [], total_due: 60, amount_paid: 40,
  }]),
}));

describe('Classes page', () => {
  it("counts only the class's own payments, not a student's extra ones", async () => {
    render(<MemoryRouter><Classes /></MemoryRouter>);

    expect(await screen.findByText('₦10 of ₦30 collected')).toBeTruthy();
    expect(screen.getByText('₦30 × 1 student')).toBeTruthy();
  });
});
