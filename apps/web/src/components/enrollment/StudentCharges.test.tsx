import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StudentCharges } from './StudentCharges';
import { linkStudentPayment, recordStudentPayment } from '../../api/client';

vi.mock('../../api/client', () => ({ recordStudentPayment: vi.fn(), linkStudentPayment: vi.fn(), undoStudentPayment: vi.fn() }));

const row = {
  enrollment_id: 3, student_id: 7, student_name: 'Ada', class_code: 'P1', serial_number: 1, payment_reference: 'MLS/P1/26-101',
  charges: [{ id: 5, name: 'School fee', payment_type: 'school_fee', amount: 2000, paid: 0 }], receipts: [], total_due: 2000, amount_paid: 0,
};
const found = {
  response: { status: 409, data: { detail: { message: 'Is it one of these?', bank_payments: [{ id: 41, date: '2026-10-02', amount: 2000, description: 'Transfer from parent', bank: 'Opay' }] } } },
};

const openDialog = async () => {
  const onRecorded = vi.fn();
  render(<StudentCharges row={row} onRecorded={onRecorded} />);
  fireEvent.click(screen.getByRole('button', { name: 'Record money for School fee, Ada' }));
  fireEvent.click(screen.getByRole('button', { name: 'Record money' }));
  await screen.findByText('Transfer from parent', { exact: false });
  return onRecorded;
};

describe('Record money when the bank already shows the amount', () => {
  beforeEach(() => {
    vi.mocked(recordStudentPayment).mockReset().mockRejectedValueOnce(found).mockResolvedValue({} as never);
    vi.mocked(linkStudentPayment).mockReset().mockResolvedValue({} as never);
  });

  it('counts the chosen bank payment toward the fee', async () => {
    const onRecorded = await openDialog();
    fireEvent.click(screen.getByRole('button', { name: /This is it/ }));
    await waitFor(() => expect(onRecorded).toHaveBeenCalled());
    expect(linkStudentPayment).toHaveBeenCalledWith(7, { enrollment_id: 3, transaction_id: 41, charge_id: 5 });
    expect(recordStudentPayment).toHaveBeenCalledTimes(1);
  });

  it('records new money only when staff say it is none of them', async () => {
    const onRecorded = await openDialog();
    fireEvent.click(screen.getByRole('button', { name: 'None of these: record new money' }));
    await waitFor(() => expect(onRecorded).toHaveBeenCalled());
    expect(vi.mocked(recordStudentPayment).mock.calls[1][1].is_new_money).toBe(true);
    expect(linkStudentPayment).not.toHaveBeenCalled();
  });
});
