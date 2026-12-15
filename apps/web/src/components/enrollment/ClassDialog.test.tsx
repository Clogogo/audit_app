import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { updateClass } from '../../api/client';
import { ClassDialog } from './ClassDialog';

vi.mock('../../api/client', () => ({ createClass: vi.fn(), updateClass: vi.fn(async () => ({})) }));

const charge = { term_id: 2, student_id: null, target_name: '', student_count: 1, collected: 0, removable: true, payment_type: 'school_fee' };
const props = {
  klass: { id: 5, code: 'P5', name: 'Primary 5', is_active: true, teacher_id: null, teacher_name: null, created_at: '' },
  term: { id: 2, name: 'Second Term' },
  charges: [
    { ...charge, id: 1, name: 'Books', amount: 500, class_code: 'P5' },
    { ...charge, id: 2, name: 'Uniform', amount: 700, class_code: 'P5', collected: 700, removable: false },
    { ...charge, id: 3, name: 'Party Money', amount: 10000, class_code: 'PS' },
  ],
  types: [{ id: 1, key: 'school_fee', label: 'School Fee', is_active: true, created_at: '' }],
  teachers: [],
  onClose: () => {},
  onSaved: () => {},
};

const choose = () => screen.getByLabelText('Choose an existing payment') as HTMLSelectElement;
const offered = () => [...choose().options].slice(1).map((o) => o.textContent);
const pick = (label: string) =>
  fireEvent.change(choose(), { target: { value: [...choose().options].find((o) => o.textContent?.startsWith(label))?.value } });
const save = async () => {
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
  await waitFor(() => expect(updateClass).toHaveBeenCalled());
  return vi.mocked(updateClass).mock.lastCall?.[1];
};

describe('ClassDialog payments', () => {
  it('lists only the fees of this class; others are picked from a dropdown', () => {
    render(<ClassDialog {...props} />);

    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Books₦500', 'Uniform (money recorded)₦700']);
    expect(offered()).toEqual(['Party Money · ₦10,000']);
  });

  it('adds a chosen fee and deletes one of its own, but not one with money', async () => {
    render(<ClassDialog {...props} />);
    expect(screen.queryByRole('button', { name: 'Remove Uniform' })).toBeNull();

    pick('Party Money');
    fireEvent.click(screen.getByRole('button', { name: 'Remove Books' }));
    expect(screen.queryByRole('button', { name: 'Remove Books' })).toBeNull();

    expect(await save()).toMatchObject({
      remove_charge_ids: [1],
      add_charges: [{ name: 'Party Money', amount: 10000, payment_type: 'school_fee' }],
    });
  });

  it('brings a deleted fee back when it is chosen again, without recreating it', async () => {
    vi.mocked(updateClass).mockClear();
    render(<ClassDialog {...props} />);
    fireEvent.click(screen.getByRole('button', { name: 'Remove Books' }));
    pick('Books');

    expect(screen.getByRole('button', { name: 'Remove Books' })).toBeTruthy();
    expect(await save()).toMatchObject({ remove_charge_ids: [], add_charges: [] });
  });

  it('does not charge a class twice for the same payment', async () => {
    vi.mocked(updateClass).mockClear();
    render(<ClassDialog {...props} />);
    const fill = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
    fill('Payment name', 'party  MONEYS');
    fill('Amount (NGN)', '10000');
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    expect(screen.queryByLabelText('Choose an existing payment')).toBeNull();   // nothing left to copy

    fill('Payment name', 'Books');
    fill('Amount (NGN)', '500');
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    expect(screen.getByText('This class already has that payment.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(updateClass).not.toHaveBeenCalled();
  });
});

describe('ClassDialog code', () => {
  const codeBox = () => screen.getByLabelText(/^Code/) as HTMLInputElement;

  it('can be changed while nothing uses it', async () => {
    vi.mocked(updateClass).mockClear();
    render(<ClassDialog {...props} />);
    fireEvent.change(codeBox(), { target: { value: 'b5' } });
    expect(await save()).toMatchObject({ code: 'B5' });
  });

  it('is locked once it is used', async () => {
    vi.mocked(updateClass).mockClear();
    render(<ClassDialog {...props} klass={{ ...props.klass, code_locked: true }} />);
    expect(codeBox().disabled).toBe(true);
    expect((await save())?.code).toBeUndefined();
  });
});
