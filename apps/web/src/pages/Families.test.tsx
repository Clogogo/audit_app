import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { Families } from './Families';
import { FamilyDetail } from './FamilyDetail';
import { api } from './classFixtures';

vi.mock('../api/client', async () => (await import('./classFixtures')).api);

const open = (path: string) => render(
  <MemoryRouter initialEntries={[path]}>
    <Routes>
      <Route path="/enrollment/families" element={<Families />} />
      <Route path="/enrollment/families/:id" element={<FamilyDetail />} />
    </Routes>
  </MemoryRouter>,
);

describe('Families', () => {
  it('lists each family with its students and what it owes', async () => {
    open('/enrollment/families');

    expect((await screen.findByRole('link', { name: 'Obi Family' })).getAttribute('href')).toBe('/enrollment/families/3');
    expect(screen.getByText('Ada Obi, Bola Ade')).toBeTruthy();
    expect(screen.getByText('₦20 owing')).toBeTruthy();
  });

  it('will not save a family with one student', async () => {
    api.listFamilies.mockResolvedValueOnce([]);
    open('/enrollment/families');
    await screen.findByText('No families yet.');
    fireEvent.click(screen.getByRole('button', { name: 'Add family' }));
    fireEvent.change(screen.getByLabelText('Family name'), { target: { value: 'Obi' } });
    fireEvent.change(screen.getByLabelText('Add a student'), { target: { value: '7' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'Add family' }).at(-1)!);

    expect(await screen.findByText('Add at least two students.')).toBeTruthy();
    expect(api.createFamily).not.toHaveBeenCalled();
  });

  it('records money for the whole family from its own page', async () => {
    open('/enrollment/families/3');
    expect(await screen.findByRole('button', { name: 'Copy family reference MLS/OBI/26-103' })).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Record family payment' }));
    fireEvent.click(screen.getByRole('button', { name: 'Record money' }));

    await waitFor(() => expect(api.recordFamilyPayment).toHaveBeenCalledWith(
      3, expect.objectContaining({ amount: 20, term_id: 1 }), expect.any(String)));
  });
});
