import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ClassDetail } from './ClassDetail';

vi.mock('../api/client', async () => (await import('./classFixtures')).api);

const open = (path: string) => render(
  <MemoryRouter initialEntries={[path]}>
    <Routes><Route path="/enrollment/classes/:code" element={<ClassDetail />} /></Routes>
  </MemoryRouter>,
);

describe('Class page', () => {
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
