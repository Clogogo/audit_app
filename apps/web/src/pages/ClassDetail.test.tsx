import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ClassDetail } from './ClassDetail';
import { api } from './classFixtures';

vi.mock('../api/client', async () => (await import('./classFixtures')).api);

const open = (path: string) => render(
  <MemoryRouter initialEntries={[path]}>
    <Routes><Route path="/enrollment/classes/:code" element={<ClassDetail />} /></Routes>
  </MemoryRouter>,
);

const submit = () => fireEvent.click(screen.getByRole('button', { name: 'Add and enroll' }));
const addChi = async () => {
  api.createStudent.mockClear();
  open('/enrollment/classes/P1');
  fireEvent.click(await screen.findByRole('button', { name: 'Add student' }));
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Chi Eze' } });
  submit();
};
const formGone = () => waitFor(() => expect(screen.queryByRole('button', { name: 'Add and enroll' })).toBeNull());

describe('Class page', () => {
  it('adds a student and enrolls them in this class in one request', async () => {
    await addChi();

    await formGone();
    expect(api.createStudent).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Chi Eze', enroll: { term_id: 1, class_code: 'P1', discount: null } }), expect.any(String));
  });

  it('retries with the same key, and takes "already submitted" as saved', async () => {
    api.createStudent.mockRejectedValueOnce(new Error('connection lost'));
    api.createStudent.mockRejectedValueOnce({ response: { status: 409 } });
    await addChi();
    await screen.findByText('Could not save the student.');

    submit();

    await formGone();
    const keys = api.createStudent.mock.calls.map((call) => (call as unknown[])[1]);
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBe(keys[1]);
  });

  it('reloads the list when closed after a failed save, in case it did save', async () => {
    api.createStudent.mockRejectedValueOnce(new Error('connection lost'));
    await addChi();
    await screen.findByText('Could not save the student.');
    api.listStudents.mockClear();

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    await waitFor(() => expect(api.listStudents).toHaveBeenCalled());
  });

  it('cannot be dismissed while it is saving', async () => {
    api.createStudent.mockImplementationOnce(() => new Promise(() => {}));
    await addChi();

    fireEvent.keyDown(screen.getByLabelText('Name'), { key: 'Escape' });

    expect(screen.queryByLabelText('Name')).not.toBeNull();
  });

  it('shows the class’s students, their balance and their fees', async () => {
    open('/enrollment/classes/P1');

    expect(await screen.findByText('Ada Obi')).toBeTruthy();
    expect(screen.getByRole('heading', { level: 1, name: 'Primary 1' })).toBeTruthy();
    expect(screen.getByText('₦20 owing')).toBeTruthy();
    expect(screen.queryByText('Bola Ade')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Payments for Ada Obi' }));
    expect(screen.getByRole('button', { name: 'Record money for Fee 2, Ada Obi' })).toBeTruthy();
  });

  it('lists students with no class, each with Enroll', async () => {
    open('/enrollment/classes/unenrolled');

    expect(await screen.findByText('Bola Ade')).toBeTruthy();
    expect(screen.queryByText('Ada Obi')).toBeNull();
    expect(screen.getByRole('button', { name: 'Enroll' })).toBeTruthy();
  });

  it('starts with the search carried from the list', async () => {
    open('/enrollment/classes/P1?q=zzz');
    expect(await screen.findByText('No matching students.')).toBeTruthy();
  });

  it('says so when there is no such class', async () => {
    open('/enrollment/classes/NOPE');
    expect(await screen.findByText('Class not found')).toBeTruthy();
  });

  it('edits a waived fee from its own line', async () => {
    const [row] = await api.listEnrollmentsForTerm();
    api.listEnrollmentsForTerm.mockResolvedValueOnce([{
      ...row,
      charges: [{ ...row.charges[0], amount: 0, paid: 0 }],
      discount: { type: 'percent', value: 100, charge_ids: [1] },
    } as never]);
    open('/enrollment/classes/P1');
    fireEvent.click(await screen.findByRole('button', { name: 'Payments for Ada Obi' }));
    fireEvent.click(screen.getByRole('button', { name: 'Edit discount on Fee 1, Ada Obi' }));
    fireEvent.change(screen.getByLabelText('Percent off'), { target: { value: '50' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    await formGone();
    expect(api.setStudentDiscount).toHaveBeenCalledWith(1, { type: 'percent', value: 50, charge_ids: [1] });
  });

  it('adds a student with a discount on a ticked fee', async () => {
    api.createStudent.mockClear();
    open('/enrollment/classes/P1');
    fireEvent.click(await screen.findByRole('button', { name: 'Add student' }));
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Chi Eze' } });
    fireEvent.change(screen.getByLabelText('Discount'), { target: { value: 'percent' } });
    fireEvent.change(screen.getByLabelText('Percent off'), { target: { value: '50' } });
    fireEvent.click(screen.getByLabelText(/School fee/));
    submit();

    await formGone();
    expect(api.createStudent).toHaveBeenCalledWith(
      expect.objectContaining({ enroll: { term_id: 1, class_code: 'P1', discount: { type: 'percent', value: 50, charge_ids: [1] } } }),
      expect.any(String));
  });
});
