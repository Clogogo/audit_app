import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createCharge } from '../../api/client';
import { ChargeDialog } from './ChargeDialog';

vi.mock('../../api/client', () => ({ createCharge: vi.fn().mockResolvedValue({}), updateCharge: vi.fn(), getTerms: vi.fn() }));

const props = {
  term: { id: 1, name: 'First Term' },
  classes: [{ id: 1, code: 'N1', name: 'Nursery 1', is_active: true, created_at: '' }],
  students: [{ student_id: 7, student_name: 'Ada', class_code: 'N1' }],
  types: [{ id: 1, key: 'school_fee', label: 'School Fee', is_active: true, created_at: '' }],
  onClose: vi.fn(),
  onSaved: vi.fn(),
};

const name = (value: string) => fireEvent.change(screen.getByLabelText('Payment name'), { target: { value } });
const submit = () => {
  fireEvent.change(screen.getByLabelText('Amount per student (NGN)'), { target: { value: '2000' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create payment' }));
};

describe('ChargeDialog', () => {
  beforeEach(() => vi.clearAllMocks());

  it('sends only the class when the payment is for a class', async () => {
    render(<ChargeDialog {...props} />);
    fireEvent.change(screen.getByLabelText('Class'), { target: { value: 'N1' } });
    name('School Fee');
    submit();
    await waitFor(() => expect(createCharge).toHaveBeenCalledWith(
      { name: 'School Fee', amount: 2000, term_id: 1, class_code: 'N1' },
    ));
  });

  it('sends only the student when the payment is for a student', async () => {
    render(<ChargeDialog {...props} />);
    fireEvent.click(screen.getByLabelText('student'));
    fireEvent.change(screen.getByLabelText('Student'), { target: { value: '7' } });
    name('School Fee');
    fireEvent.change(screen.getByLabelText('Amount (NGN)'), { target: { value: '2000' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create payment' }));
    await waitFor(() => expect(createCharge).toHaveBeenCalledWith(
      { name: 'School Fee', amount: 2000, term_id: 1, student_id: 7 },
    ));
  });

  it('asks for a target before saving', () => {
    render(<ChargeDialog {...props} />);
    submit();
    expect(screen.getByRole('alert').textContent).toContain('Choose a class.');
    expect(createCharge).not.toHaveBeenCalled();
  });

  it('offers no class choice when opened for a student', async () => {
    render(<ChargeDialog {...props} studentId={7} />);
    expect(screen.queryByRole('radio')).toBeNull();
    expect(screen.queryByLabelText('Class')).toBeNull();
    name('School Fee');
    fireEvent.change(screen.getByLabelText('Amount (NGN)'), { target: { value: '2000' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create payment' }));
    await waitFor(() => expect(createCharge).toHaveBeenCalledWith(
      { name: 'School Fee', amount: 2000, term_id: 1, student_id: 7 },
    ));
  });

  it('saves a name that is new, with the Active choice', async () => {
    render(<ChargeDialog {...props} />);
    expect(screen.queryByLabelText(/Active/)).toBeNull();
    fireEvent.change(screen.getByLabelText('Class'), { target: { value: 'N1' } });
    name('Excursion');
    fireEvent.click(screen.getByLabelText(/Active/));
    submit();
    await waitFor(() => expect(createCharge).toHaveBeenCalledWith(
      { name: 'Excursion', amount: 2000, term_id: 1, class_code: 'N1', active: false },
    ));
  });

  it('treats a plural of a saved name as that name', () => {
    render(<ChargeDialog {...props} />);
    name('school  FEES');
    expect(screen.queryByLabelText(/Active/)).toBeNull();
  });

  it('suggests only the names that payments use', () => {
    const type = { id: 2, key: 'school_fee', label: 'Termly Fees', is_active: true, created_at: '' };
    render(<ChargeDialog {...props} types={[
      { ...type, used_names: ['School Fee'] },
      { ...type, id: 3, key: 'pre_school', label: 'Pre School', used_names: [] },
      { ...type, id: 4, key: 'old', label: 'Old', is_active: false, used_names: ['Old Levy'] },
    ]} />);
    const offered = [...document.querySelectorAll('#payment-names option')].map((o) => o.getAttribute('value'));
    expect(offered).toEqual(['School Fee']);
    name('school fee');
    expect(screen.queryByLabelText(/Active/)).toBeNull();
  });
});
