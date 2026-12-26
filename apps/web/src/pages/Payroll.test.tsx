import { act, within, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AppDialogs } from '../components/AppDialogs';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Payroll } from './Payroll';
import { addOtherDeduction, computePayroll, createTeacherBonus, getSavedReconciliation, getBonusTypes, getNextPayrollMonth, getTerms, listStaffMembers, processPayroll, reconcilePayroll, resetPayroll, updateStaffMember } from '../api/client';
import type { BonusType, PayrollLine, PayrollReconcileLine, PayrollReconcileResult, StaffMember } from '../api/types';

vi.mock('../api/client', () => ({
  computePayroll: vi.fn(),
  getSavedReconciliation: vi.fn(),
  addOtherDeduction: vi.fn(),
  getNextPayrollMonth: vi.fn(),
  processPayroll: vi.fn(),
  resetPayroll: vi.fn(),
  listStaffMembers: vi.fn(),
  updateStaffMember: vi.fn(),
  getBonusTypes: vi.fn(),
  getTerms: vi.fn(),
  createTeacherBonus: vi.fn(),
  updateTeacherBonus: vi.fn(),
  reconcilePayroll: vi.fn(),
}));

const staffLine = (id: number, name: string, gross: number): PayrollLine => ({
  staff_id: id, full_name: name, role: null, gross_salary: gross, bonus: 0, loan_deduction: 0,
  advance_deduction: 0, other_deductions: 0, net_salary: gross, is_paid: false, paid_date: null,
  entry_id: null, transaction_id: null, paid_amount: null,
});

const scheduleLine = (id: number, name: string, amount: number, over: Partial<PayrollReconcileLine> = {}): PayrollReconcileLine => ({
  row_number: id, name, account_number: null, expected_amount: amount, paid_amount: amount, difference: 0,
  status: 'matched', transaction_ids: [id], paid_to: name, paid_date: '2026-03-30', note: null,
  extra_payment_ids: [], extra_paid_amount: 0, paid_account: null, paid_bank: null, suggested_payments: [], account_source: null, directory_account: null, account_check: null,
  staff_id: id, staff_name: name, computed_net: amount, net_difference: 0, in_sync: true, ...over,
});

const result = (lines: PayrollReconcileLine[]): PayrollReconcileResult => ({
  year: 2026, month: 3, lines, skipped_rows: [], notes: [], unlinked_staff: [], unmatched_transactions: [],
  summary: { rows: lines.length, matched: lines.length, underpaid: 0, overpaid: 0, not_paid: 0, expected_total: 0, paid_total: 0, unmatched_payments: 0, unmatched_total: 0 },
});

const loadSchedule = async () => {
  fireEvent.change(screen.getByLabelText('Payroll schedule'), { target: { files: [new File(['x'], 's.xlsx')] } });
  fireEvent.click(screen.getByRole('button', { name: /^reconcile$/i }));
  await waitFor(() => expect(reconcilePayroll).toHaveBeenCalled());
};
const processButton = () => screen.findByRole('button', { name: /process payroll/i });

// This test environment has no working localStorage; Payroll keeps its "skip" flags there.
const memoryStorage = () => {
  const store = new Map<string, string>();
  return {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => { store.set(k, String(v)); },
    removeItem: (k: string) => { store.delete(k); },
    clear: () => store.clear(),
  };
};

describe('Payroll page', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage());
    vi.mocked(getNextPayrollMonth).mockReset();
    vi.mocked(computePayroll).mockReset();
    vi.mocked(getNextPayrollMonth).mockResolvedValue({ year: 2026, month: 3 });
    vi.mocked(computePayroll).mockResolvedValue([staffLine(1, 'Ada Obi', 15000), staffLine(2, 'Bola Eze', 20000)]);
    vi.mocked(processPayroll).mockReset();
    vi.mocked(reconcilePayroll).mockReset();
    vi.mocked(getSavedReconciliation).mockReset().mockResolvedValue(null);
    vi.mocked(addOtherDeduction).mockReset().mockResolvedValue({ staff_id: 1, other_deductions: 2000, net_salary: 13000 });
  });

  it('opens on the latest month whose payroll is not fully processed', async () => {
    render(<Payroll />);
    expect(await screen.findByText('March 2026 Payroll')).toBeInTheDocument();
    // the heading renders before the effect that fetches the month
    await waitFor(() => expect(computePayroll).toHaveBeenCalledWith(2026, 3));
    expect(computePayroll).toHaveBeenCalledTimes(1);
  });

  it('falls back to the current month when the start month cannot be fetched', async () => {
    vi.mocked(getNextPayrollMonth).mockRejectedValue(new Error('offline'));
    render(<Payroll />);
    const now = new Date();
    await waitFor(() => expect(computePayroll).toHaveBeenCalledWith(now.getFullYear(), now.getMonth() + 1));
  });

  it('cannot process until the schedule is loaded', async () => {
    render(<Payroll />);
    expect(await processButton()).toBeDisabled();
    expect(screen.getByText(/Load the payroll schedule above/)).toBeInTheDocument();
  });

  it('keeps a freshly uploaded schedule when the older saved-schedule request answers late', async () => {
    let answer!: (value: null) => void;
    vi.mocked(getSavedReconciliation).mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    vi.mocked(reconcilePayroll).mockResolvedValue(result([scheduleLine(1, 'Ada Obi', 15000), scheduleLine(2, 'Bola Eze', 20000)]));
    render(<Payroll />);
    await waitFor(() => expect(getSavedReconciliation).toHaveBeenCalled());
    await loadSchedule();
    const button = await processButton();
    await waitFor(() => expect(button).toBeEnabled());

    await act(async () => answer(null));

    expect(await processButton()).toBeEnabled();
  });

  it('processes with the schedule once every pending teacher matches the schedule and the bank', async () => {
    vi.mocked(reconcilePayroll).mockResolvedValue(result([scheduleLine(1, 'Ada Obi', 15000), scheduleLine(2, 'Bola Eze', 20000)]));
    vi.mocked(processPayroll).mockResolvedValue([]);
    render(<Payroll />);
    await screen.findByText('March 2026 Payroll');
    await loadSchedule();

    const button = await processButton();
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);

    await waitFor(() => expect(processPayroll).toHaveBeenCalled());
    const [year, month, lines, , schedule] = vi.mocked(processPayroll).mock.calls[0];
    expect([year, month]).toEqual([2026, 3]);
    expect(lines.map((l) => l.staff_id)).toEqual([1, 2]);
    expect(lines.every((l) => l.transaction_id === undefined)).toBe(true);
    expect(schedule).toEqual([
      { row_number: 1, name: 'Ada Obi', amount: 15000, account_number: null },
      { row_number: 2, name: 'Bola Eze', amount: 20000, account_number: null },
    ]);
    // the month is reloaded after a successful process, and no error is shown
    await waitFor(() => expect(computePayroll).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('tells the user when the bank paid a different amount, without adjusting anything', async () => {
    vi.mocked(reconcilePayroll).mockResolvedValue(result([scheduleLine(1, 'Ada Obi', 15000), scheduleLine(2, 'Bola Eze', 20000)]));
    vi.mocked(processPayroll).mockResolvedValue([
      { id: 1, staff_id: 1, full_name: 'Ada Obi', net_salary: 15000, paid_amount: 15018.6, bonus: 0 },
      { id: 2, staff_id: 2, full_name: 'Bola Eze', net_salary: 20000, paid_amount: 20000, bonus: 0 },
    ] as never);
    render(<Payroll />);
    await screen.findByText('March 2026 Payroll');
    await loadSchedule();
    const button = await processButton();
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);

    const notice = await screen.findByText(/Ada Obi: bank paid/);
    expect(notice).toHaveTextContent('18.60 more than the computed net');
    expect(screen.queryByText(/Bola Eze: bank paid/)).not.toBeInTheDocument();   // exact payment: no notice
    expect(screen.queryByText(/added to Bonus/)).not.toBeInTheDocument();
  });

  it('still allows processing when a payment or the payroll total differs, and says it will be noted', async () => {
    vi.mocked(reconcilePayroll).mockResolvedValue(result([
      scheduleLine(1, 'Ada Obi', 15000, { status: 'underpaid', paid_amount: 12000 }),
      scheduleLine(2, 'Bola Eze', 18000),   // bank agrees with the schedule, the directory says 20,000
    ]));
    render(<Payroll />);
    await screen.findByText('March 2026 Payroll');
    await loadSchedule();

    expect(await screen.findByText('Underpaid (₦12,000.00)')).toBeInTheDocument();
    expect(screen.getByText(/Total differs by/)).toBeInTheDocument();
    expect(screen.getByText(/2 staff differ from the schedule .* saved as a note/)).toBeInTheDocument();
    expect(await processButton()).toBeEnabled();
  });

  it('still blocks processing when nobody was paid', async () => {
    vi.mocked(reconcilePayroll).mockResolvedValue(result([
      scheduleLine(1, 'Ada Obi', 15000, { status: 'not_paid', paid_amount: 0 }), scheduleLine(2, 'Bola Eze', 20000),
    ]));
    render(<Payroll />);
    await screen.findByText('March 2026 Payroll');
    await loadSchedule();
    expect(await screen.findByText(/1 staff need attention before processing/)).toBeInTheDocument();
    expect(await processButton()).toBeDisabled();
  });

  it('lets the user skip the blocked staff and process the rest', async () => {
    vi.mocked(reconcilePayroll).mockResolvedValue(result([scheduleLine(1, 'Ada Obi', 15000, { status: 'not_paid', paid_amount: 0 }), scheduleLine(2, 'Bola Eze', 20000)]));
    vi.mocked(processPayroll).mockResolvedValue([]);
    render(<Payroll />);
    await screen.findByText('March 2026 Payroll');
    await loadSchedule();

    fireEvent.click((await screen.findAllByRole('button', { name: 'Skip' }))[0]);
    const button = await processButton();
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() => expect(processPayroll).toHaveBeenCalled());
    expect(vi.mocked(processPayroll).mock.calls[0][2].map((l) => l.staff_id)).toEqual([2]);
  });

  it('keeps the skipped staff of the month moved on to when an earlier reset finishes late', async () => {
    let finish!: () => void;
    vi.mocked(resetPayroll).mockReturnValue(new Promise((resolve) => { finish = () => resolve(undefined as never); }));
    vi.mocked(computePayroll).mockImplementation(async (_year, month) => month === 3
      ? [{ ...staffLine(1, 'Ada Obi', 15000), is_paid: true, entry_id: 1 }]
      : [staffLine(1, 'Ada Obi', 15000)]);
    render(<><Payroll /><AppDialogs /></>);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Payroll' }));
    fireEvent.click(screen.getByRole('button', { name: 'Yes, Edit Payroll' }));
    await waitFor(() => expect(resetPayroll).toHaveBeenCalled());
    fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Skip' }));
    expect(screen.queryByRole('button', { name: 'Skip' })).not.toBeInTheDocument();

    await act(async () => finish());

    expect(screen.queryByRole('button', { name: 'Skip' })).not.toBeInTheDocument();
    expect(screen.queryByText(/March 2026 payroll is now editable/)).not.toBeInTheDocument();
  });

  it('does not show one month\'s processing result under another', async () => {
    let finish!: (value: never) => void;
    vi.mocked(reconcilePayroll).mockResolvedValue(result([scheduleLine(1, 'Ada Obi', 15000), scheduleLine(2, 'Bola Eze', 20000)]));
    vi.mocked(processPayroll).mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    render(<Payroll />);
    await screen.findByText('March 2026 Payroll');
    await loadSchedule();
    const button = await processButton();
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    await waitFor(() => expect(processPayroll).toHaveBeenCalled());
    fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
    await screen.findByText('April 2026 Payroll');

    await act(async () => finish([{ id: 1, staff_id: 1, full_name: 'Ada Obi', net_salary: 15000, paid_amount: 15018.6, bonus: 0 }] as never));

    expect(screen.queryByText(/Ada Obi: bank paid/)).not.toBeInTheDocument();
    expect(screen.queryByText(/payroll processed and matched/)).not.toBeInTheDocument();
  });

  it('lists the server\'s reasons when it refuses to process', async () => {
    vi.mocked(reconcilePayroll).mockResolvedValue(result([scheduleLine(1, 'Ada Obi', 15000), scheduleLine(2, 'Bola Eze', 20000)]));
    vi.mocked(processPayroll).mockRejectedValue({ response: { status: 422, data: { detail: {
      message: 'Cannot process payroll: 1 staff member(s) do not agree with the schedule and bank payments',
      issues: [{ staff_id: 1, full_name: 'Ada Obi', kind: 'underpaid', message: 'Bank paid ₦12,000.00, ₦3,000.00 less than the schedule (₦15,000.00).', expected: 15000, paid: 12000, computed: null }],
    } } } });
    render(<Payroll />);
    await screen.findByText('March 2026 Payroll');
    await loadSchedule();
    const button = await processButton();
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Cannot process payroll');
    expect(alert).toHaveTextContent('Ada Obi');
    expect(alert).toHaveTextContent('3,000.00 less than the schedule');
  });

  const answer = async (button: string) => {
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: button }));
  };

  describe('deactivating staff who are no longer employed', () => {
    const member = { id: 1, full_name: 'Ada Obi', role: null, bank_name: null, account_number: null, monthly_gross: 15000,
      start_date: null, end_date: null, is_active: true, notes: null, created_at: '', updated_at: '' } as StaffMember;

    beforeEach(() => {
      vi.mocked(listStaffMembers).mockReset().mockResolvedValue([member]);
      vi.mocked(updateStaffMember).mockReset().mockResolvedValue({ ...member, is_active: false });
    });

    it('deactivates in the directory after confirming, then reloads the month', async () => {
      render(<><Payroll /><AppDialogs /></>);
      await screen.findByText('March 2026 Payroll');
      fireEvent.click((await screen.findAllByRole('button', { name: 'Deactivate' }))[0]);
      await answer('Deactivate');

      await waitFor(() => expect(updateStaffMember).toHaveBeenCalledWith(1, expect.objectContaining({ full_name: 'Ada Obi', is_active: false })));
      await waitFor(() => expect(computePayroll).toHaveBeenCalledTimes(2));
    });

    it('does nothing when the confirmation is cancelled', async () => {
      render(<><Payroll /><AppDialogs /></>);
      await screen.findByText('March 2026 Payroll');
      fireEvent.click((await screen.findAllByRole('button', { name: 'Deactivate' }))[0]);
      await answer('Cancel');
      expect(updateStaffMember).not.toHaveBeenCalled();
    });

    it('reports a failure instead of silently continuing', async () => {
      vi.mocked(updateStaffMember).mockRejectedValue(new Error('boom'));
      render(<><Payroll /><AppDialogs /></>);
      await screen.findByText('March 2026 Payroll');
      fireEvent.click((await screen.findAllByRole('button', { name: 'Deactivate' }))[0]);
      await answer('Deactivate');
      expect(await screen.findByRole('alert')).toHaveTextContent('Could not deactivate Ada Obi');
    });
  });

  describe('saved schedule and adjustments', () => {
    const gap = (net_difference: number) => result([scheduleLine(1, 'Ada Obi', 15000 - net_difference, {
      computed_net: 15000, net_difference, in_sync: false, status: 'matched',
    })]);

    const deduct = async () => {
      render(<><Payroll /><AppDialogs /></>);
      fireEvent.click(await screen.findByRole('button', { name: /Deduct ₦2,000/ }));
      await answer('Deduct');
    };

    it('does not let the previous month\'s refresh replace the month now shown', async () => {
      let march!: (value: PayrollReconcileResult) => void;
      let april!: (value: PayrollReconcileResult) => void;
      vi.mocked(getSavedReconciliation)
        .mockResolvedValueOnce(gap(2000))
        .mockReturnValueOnce(new Promise((resolve) => { march = resolve; }))
        .mockReturnValueOnce(new Promise((resolve) => { april = resolve; }));
      await deduct();
      await waitFor(() => expect(getSavedReconciliation).toHaveBeenCalledTimes(2));
      fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
      await waitFor(() => expect(getSavedReconciliation).toHaveBeenCalledTimes(3));

      await act(async () => march(gap(2000)));
      await act(async () => april({ ...gap(0), month: 4 }));

      expect(screen.getByText(/Schedule vs bank — April 2026/)).toBeInTheDocument();
      expect(screen.queryByText(/Schedule vs bank — March 2026/)).not.toBeInTheDocument();
    });

    it('does not reload the previous month when a save finishes after moving on', async () => {
      let save!: (value: { staff_id: number; other_deductions: number; net_salary: number }) => void;
      vi.mocked(getSavedReconciliation).mockResolvedValueOnce(gap(2000));
      vi.mocked(addOtherDeduction).mockReturnValue(new Promise((resolve) => { save = resolve; }));
      await deduct();
      await waitFor(() => expect(addOtherDeduction).toHaveBeenCalled());
      fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
      await waitFor(() => expect(computePayroll).toHaveBeenLastCalledWith(2026, 4));

      await act(async () => save({ staff_id: 1, other_deductions: 2000, net_salary: 13000 }));

      expect(computePayroll).toHaveBeenLastCalledWith(2026, 4);
    });

    it('does not write a saved deduction into the month moved on to', async () => {
      let save!: (value: { staff_id: number; other_deductions: number; net_salary: number }) => void;
      vi.mocked(getSavedReconciliation).mockResolvedValueOnce(gap(2000));
      vi.mocked(addOtherDeduction).mockReturnValue(new Promise((resolve) => { save = resolve; }));
      await deduct();
      await waitFor(() => expect(addOtherDeduction).toHaveBeenCalled());
      fireEvent.click(screen.getByRole('button', { name: 'Next month' }));
      await waitFor(() => expect(computePayroll).toHaveBeenLastCalledWith(2026, 4));
      await screen.findAllByRole('button', { name: 'Skip' });

      await act(async () => save({ staff_id: 1, other_deductions: 2000, net_salary: 13000 }));

      expect(screen.getAllByTitle('Amount').map((i) => (i as HTMLInputElement).value)).not.toContain('2000');
      expect(screen.queryByText(/was added to Ada Obi/)).not.toBeInTheDocument();
    });

    it('reopens the schedule saved for the month without uploading anything', async () => {
      vi.mocked(getSavedReconciliation).mockResolvedValue({ ...gap(0), saved_at: '2026-03-30T10:00:00' });
      render(<><Payroll /><AppDialogs /></>);
      expect(await screen.findByText(/Schedule vs bank — March 2026/)).toHaveTextContent('saved');
      expect(getSavedReconciliation).toHaveBeenCalledWith(2026, 3);
      expect(reconcilePayroll).not.toHaveBeenCalled();
    });

    it('adds the gap as an other deduction after confirming, then re-compares', async () => {
      vi.mocked(getSavedReconciliation).mockResolvedValue(gap(2000));
      render(<><Payroll /><AppDialogs /></>);
      fireEvent.click(await screen.findByRole('button', { name: /Deduct ₦2,000/ }));
      expect(await screen.findByRole('dialog')).toHaveTextContent('Ada Obi');
      await answer('Deduct');
      await waitFor(() => expect(addOtherDeduction).toHaveBeenCalledWith(2026, 3, 1, 2000));
      await waitFor(() => expect(getSavedReconciliation).toHaveBeenCalledTimes(2));
      expect(computePayroll).toHaveBeenCalledTimes(2);
    });

    it('does nothing when the deduction is not confirmed, and reports a failure', async () => {
      vi.mocked(getSavedReconciliation).mockResolvedValue(gap(2000));
      render(<><Payroll /><AppDialogs /></>);
      fireEvent.click(await screen.findByRole('button', { name: /Deduct ₦2,000/ }));
      await answer('Cancel');
      expect(addOtherDeduction).not.toHaveBeenCalled();
      vi.mocked(addOtherDeduction).mockRejectedValue(new Error('boom'));
      fireEvent.click(screen.getByRole('button', { name: /Deduct ₦2,000/ }));
      await answer('Deduct');
      expect(await screen.findByRole('alert')).toHaveTextContent('Could not add the deduction for Ada Obi');
    });
  });

  describe('bank account details are read only in reconciliation', () => {
    const withMismatch = () => result([scheduleLine(1, 'Ada Obi', 15000, {
      account_check: 'missing', paid_account: '7038692765', paid_bank: 'OPay', paid_to: 'PATRICIA NKECHI OGOGO',
    }), scheduleLine(2, 'Bola Eze', 20000)]);

    it('shows the bank-paid account without offering to update the directory', async () => {
      vi.mocked(reconcilePayroll).mockResolvedValue(withMismatch());
      vi.mocked(updateStaffMember).mockReset();
      render(<Payroll />);
      await screen.findByText('March 2026 Payroll');
      await loadSchedule();
      expect(screen.getByText(/the bank paid/)).toHaveTextContent('PATRICIA NKECHI OGOGO');
      expect(screen.getByText(/the bank paid/)).toHaveTextContent('7038692765');
      expect(screen.queryByRole('button', { name: /account.*directory|directory.*account/i })).not.toBeInTheDocument();
      expect(updateStaffMember).not.toHaveBeenCalled();
    });
  });

  describe('adding a bonus from the payroll', () => {
    const ada = { id: 1, full_name: 'Ada Obi', role: null, bank_name: null, account_number: null, monthly_gross: 15000,
      start_date: null, end_date: null, is_active: true, notes: null, created_at: '', updated_at: '' } as StaffMember;
    const oneTime = { id: 1, key: 'one_time', label: 'One time Bonus', description: 'A single award', calculation_method: 'flat_amount',
      basis_is_salary: true, default_percentage: 0, is_active: true } as BonusType;

    beforeEach(() => {
      vi.mocked(listStaffMembers).mockReset().mockResolvedValue([ada]);
      vi.mocked(getBonusTypes).mockReset().mockResolvedValue([oneTime]);
      vi.mocked(getTerms).mockReset().mockResolvedValue([]);
      vi.mocked(createTeacherBonus).mockReset().mockResolvedValue({} as never);
    });

    it('no longer lets a bonus be typed into the payroll row', async () => {
      render(<Payroll />);
      await screen.findByText('March 2026 Payroll');
      await screen.findAllByRole('button', { name: /Add bonus for/ });
      // gross and other deductions are still editable amount boxes; the bonus is not one
      expect(screen.getAllByTitle('Amount')).toHaveLength(4);   // 2 staff x (gross, other)
    });

    it('opens the Bonuses form for that staff member and month, saves a bonus record, and reloads', async () => {
      render(<Payroll />);
      await screen.findByText('March 2026 Payroll');
      fireEvent.click((await screen.findAllByRole('button', { name: 'Add bonus for Ada Obi' }))[0]);

      const dialog = await screen.findByRole('dialog', { name: 'Add Bonus' });
      expect((screen.getByTitle('Select staff member') as HTMLSelectElement).value).toBe('1');
      expect((screen.getByTitle('Payroll month') as HTMLSelectElement).value).toBe('3');
      fireEvent.change(screen.getByTitle('Select bonus type'), { target: { value: 'one_time' } });
      const amount = screen.getByText('Bonus Amount (₦)').parentElement!.querySelector('input')!;
      fireEvent.change(amount, { target: { value: '5000' } });
      fireEvent.click(screen.getByRole('button', { name: 'Add Bonus' }));

      await waitFor(() => expect(createTeacherBonus).toHaveBeenCalled());
      expect(vi.mocked(createTeacherBonus).mock.calls[0][0]).toMatchObject({
        staff_id: 1, bonus_type: 'one_time', frequency: 'onetime', period_year: 2026, period_month: 3,
        basis_amount: 15000,
      });
      expect(vi.mocked(createTeacherBonus).mock.calls[0][0].percentage).toBeCloseTo(33.33, 1);
      await waitFor(() => expect(computePayroll).toHaveBeenCalledTimes(2));
      expect(dialog).not.toBeInTheDocument();
    });

    it('keeps the form open and shows the reason when saving fails', async () => {
      vi.mocked(createTeacherBonus).mockRejectedValue({ response: { data: { detail: 'Bonus type is not active' } } });
      render(<Payroll />);
      await screen.findByText('March 2026 Payroll');
      fireEvent.click((await screen.findAllByRole('button', { name: 'Add bonus for Ada Obi' }))[0]);
      await screen.findByRole('dialog', { name: 'Add Bonus' });
      fireEvent.change(screen.getByTitle('Select bonus type'), { target: { value: 'one_time' } });
      fireEvent.click(screen.getByRole('button', { name: 'Add Bonus' }));
      expect(await screen.findByText('Bonus type is not active')).toBeInTheDocument();
      expect(screen.getByRole('dialog', { name: 'Add Bonus' })).toBeInTheDocument();
    });
  });
});
