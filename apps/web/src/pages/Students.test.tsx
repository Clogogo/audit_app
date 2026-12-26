import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { listStudents, promoteStudents, updateStudent, getTerms, listEnrollmentsForTerm } from '../api/client';
import { Students } from './Students';

vi.mock('../api/client', () => ({
  getTerms: vi.fn(),
  listClasses: vi.fn(async () => [{ id: 1, code: 'N1', name: 'Nursery 1', is_active: true }, { id: 2, code: 'N2', name: 'Nursery 2', is_active: true }]),
  listStudents: vi.fn(),
  updateStudent: vi.fn(async () => ({})),
  promoteStudents: vi.fn(async () => ({ moved: 1, skipped: 0 })),
  listEnrollmentsForTerm: vi.fn(async () => []),
}));

const student = (id: number, name: string, extra = {}) => ({
  id, name, is_active: true, created_at: '', current_class: 'N1', current_payment_reference: `MLS/N1/26-10${id}`,
  guardian_name: 'Parent', guardian_phone: null, ...extra,
});
const term = { id: 5, name: 'First Term 2027', term_number: 1, academic_year: 2027, start_date: '2027-09-01', end_date: '2027-12-15' };
const row = async (name: string) => (await screen.findByText(name)).closest('li') as HTMLElement;

describe('Students page', () => {
  beforeEach(() => {
    vi.mocked(getTerms).mockReset().mockResolvedValue([term] as never);
    vi.mocked(listStudents).mockReset().mockResolvedValue([student(1, 'Ada Obi'), student(2, 'Bola Ade', { is_active: false, current_class: 'N2' })]);
    vi.mocked(listEnrollmentsForTerm).mockReset().mockResolvedValue([]);
    vi.mocked(updateStudent).mockClear();
    vi.mocked(promoteStudents).mockClear();
  });

  it('lists every student in one list with their class', async () => {
    render(<Students />);

    expect(within(await row('Ada Obi')).getByText(/Nursery 1/)).toBeInTheDocument();
    expect(within(await row('Bola Ade')).getByText('Deactivated')).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText('Search name or code…'), { target: { value: 'bola' } });
    expect(screen.queryByText('Ada Obi')).toBeNull();
  });

  it('deactivates a student without losing their details', async () => {
    render(<Students />);

    fireEvent.click(within(await row('Ada Obi')).getByRole('button', { name: 'Deactivate Ada Obi' }));

    await waitFor(() => expect(updateStudent).toHaveBeenCalledWith(1, { name: 'Ada Obi', guardian_name: 'Parent', guardian_phone: null, is_active: false }));
  });

  it('promotes the ticked students into a first term', async () => {
    render(<Students />);
    fireEvent.click(within(await row('Ada Obi')).getByRole('checkbox', { name: 'Select Ada Obi' }));
    fireEvent.change(screen.getByLabelText('Move to class'), { target: { value: 'N2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Promote 1 student' }));

    await waitFor(() => expect(promoteStudents).toHaveBeenCalledWith(5, 'N2', [1]));
  });

  it('moves each ticked student to the class above unless another is chosen', async () => {
    render(<Students />);
    const ada = await row('Ada Obi');
    expect(within(ada).getByText(/Nursery 1 → Nursery 2/)).toBeInTheDocument();
    fireEvent.click(within(ada).getByRole('checkbox', { name: 'Select Ada Obi' }));
    fireEvent.click(screen.getByRole('button', { name: 'Promote 1 student' }));

    await waitFor(() => expect(promoteStudents).toHaveBeenCalledWith(5, null, [1]));
  });

  it('shows who has already been placed in the new year', async () => {
    vi.mocked(listEnrollmentsForTerm).mockResolvedValue([{ student_id: 1, class_code: 'N2' }] as never);
    render(<Students />);

    expect(await within(await row('Ada Obi')).findByText(/Nursery 2 this term/)).toBeInTheDocument();
    expect(within(await row('Ada Obi')).queryByText(/→/)).toBeNull();
  });

  it('does not promote a ticked student the search has hidden', async () => {
    render(<Students />);
    fireEvent.click(within(await row('Ada Obi')).getByRole('checkbox', { name: 'Select Ada Obi' }));
    fireEvent.change(screen.getByPlaceholderText('Search name or code…'), { target: { value: 'bola' } });

    expect(screen.getByRole('button', { name: 'Promote 0 students' })).toBeDisabled();
  });

  it('offers promotion only when a first term is chosen', async () => {
    vi.mocked(getTerms).mockResolvedValue([{ ...term, term_number: 2 }] as never);
    render(<Students />);

    await row('Ada Obi');
    expect(screen.queryByRole('checkbox', { name: 'Select Ada Obi' })).toBeNull();
    expect(screen.getByText(/choose a first term/i)).toBeInTheDocument();
  });
});
