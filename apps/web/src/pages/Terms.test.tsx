import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Terms } from './Terms';
import { createTerm, getTerms } from '../api/client';

vi.mock('../api/client', () => ({
  getTerms: vi.fn(), createTerm: vi.fn(), updateTerm: vi.fn(), deleteTerm: vi.fn(),
}));

describe('Terms page closing date', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getTerms).mockResolvedValue([]);
    vi.mocked(createTerm).mockResolvedValue({} as never);
  });

  const fill = async (closing: string) => {
    render(<Terms />);
    fireEvent.click((await screen.findAllByRole('button', { name: /add term/i }))[0]);
    fireEvent.change(screen.getByLabelText(/name/i), { target: { value: 'First' } });
    fireEvent.change(screen.getByLabelText(/start date/i), { target: { value: '2026-09-07' } });
    fireEvent.change(screen.getByLabelText(/end date/i), { target: { value: '2026-12-11' } });
    fireEvent.change(screen.getByLabelText(/closing date/i), { target: { value: closing } });
    fireEvent.click(screen.getAllByRole('button', { name: /add term/i }).at(-1)!);
    await waitFor(() => expect(createTerm).toHaveBeenCalled());
  };

  it('saves the closing date', async () => {
    await fill('2026-12-18');
    expect(vi.mocked(createTerm).mock.calls[0][0].closing_date).toBe('2026-12-18');
  });

  it('sends no closing date when it is left blank', async () => {
    await fill('');
    expect(vi.mocked(createTerm).mock.calls[0][0].closing_date).toBeNull();
  });
});
