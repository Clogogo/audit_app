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

const addChi = async () => {
  open('/enrollment/classes/P1');
  fireEvent.click(await screen.findByRole('button', { name: 'Add student' }));
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Chi Eze' } });
  fireEvent.click(screen.getByRole('button', { name: 'Add and enroll' }));
};

describe('Class page', () => {
  it('adds a student and enrolls them in this class in one go', async () => {
    api.createStudent.mockClear();
    api.createEnrollment.mockClear();
    await addChi();

    await waitFor(() => expect(api.createEnrollment).toHaveBeenCalledWith(9, { term_id: 1, class_code: 'P1' }));
    expect(api.createStudent).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Add and enroll' })).toBeNull());
  });

  it('does not add the student twice when enrolling is retried', async () => {
    api.createStudent.mockClear();
    api.createEnrollment.mockClear();
    api.createEnrollment.mockRejectedValueOnce(new Error('offline'));
    await addChi();
    expect(await screen.findByText(/saved, but not enrolled/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Add and enroll' }));

    await waitFor(() => expect(api.createEnrollment).toHaveBeenCalledTimes(2));
    expect(api.createStudent).toHaveBeenCalledTimes(1);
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
});
