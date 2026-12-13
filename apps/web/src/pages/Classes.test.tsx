import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { Classes } from './Classes';
import { api } from './classFixtures';

vi.mock('../api/client', async () => (await import('./classFixtures')).api);

const show = async () => {
  render(<MemoryRouter><Classes /></MemoryRouter>);
  await screen.findByText('₦10 of ₦30 collected');
};
const href = (name: string) => screen.getByRole('link', { name }).getAttribute('href');

describe('Classes page', () => {
  it("counts only the class's own payments, not a student's extra ones", async () => {
    await show();
    expect(screen.getByText('₦30 × 1 student')).toBeTruthy();
  });

  it('is a grid of cards that each open their own page', async () => {
    await show();
    expect(href('Primary 1')).toBe('/enrollment/classes/P1');
    expect(href('Primary 2')).toBe('/enrollment/classes/P2');
    expect(href('Not enrolled this term')).toBe('/enrollment/classes/unenrolled');
    expect(screen.queryByText('Ada Obi')).toBeNull();
  });

  it('narrows to the cards holding the student searched for, and passes the search on', async () => {
    await show();
    fireEvent.change(screen.getByPlaceholderText('Search name or reference…'), { target: { value: '26-101' } });

    expect(screen.getByText('Ada Obi')).toBeTruthy();
    expect(screen.queryByText('Primary 2')).toBeNull();
    expect(screen.queryByText('Not enrolled this term')).toBeNull();
    expect(href('Primary 1')).toBe('/enrollment/classes/P1?q=26-101');
  });

  it('never shows the classes before the term’s students have arrived', async () => {
    const terms = await api.getTerms();
    api.getTerms.mockImplementationOnce(() => new Promise((done) => setTimeout(() => done(terms), 50)));
    render(<MemoryRouter><Classes /></MemoryRouter>);
    await screen.findByRole('link', { name: 'Primary 1' });
    expect(screen.getByText('1 student')).toBeTruthy();
  });

  it('runs Auto-Match', async () => {
    await show();
    fireEvent.click(screen.getByRole('button', { name: 'Auto-Match bank payments' }));
    await waitFor(() => expect(api.autoMatchStudentPayments).toHaveBeenCalled());
    expect(await screen.findByText('Matched 2 bank payments to students.')).toBeTruthy();
  });
});
