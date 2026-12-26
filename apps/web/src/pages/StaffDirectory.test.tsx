import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { StaffDirectory } from './StaffDirectory';
import { createStaffMember } from '../api/client';

vi.mock('../api/client', () => ({
  listStaffMembers: vi.fn().mockResolvedValue([]), createStaffMember: vi.fn().mockResolvedValue({}),
  updateStaffMember: vi.fn(), deleteStaffMember: vi.fn(), getStaffAISummary: vi.fn().mockResolvedValue({ available: false }),
}));
vi.mock('../hooks/useStaffAISummary', () => ({ useStaffAISummary: () => ({ data: null, loading: false }) }));

describe('Staff PAYE deductions', () => {
  it('saves the yearly rent and pension with the staff member', async () => {
    render(<MemoryRouter><StaffDirectory /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole('button', { name: /add staff/i }))[0]);
    fireEvent.change(screen.getByPlaceholderText(/Adewale/), { target: { value: 'Ada' } });
    fireEvent.change(screen.getByLabelText('Rent paid'), { target: { value: '1000000' } });
    fireEvent.change(screen.getByLabelText('Pension'), { target: { value: '240000' } });
    fireEvent.click(screen.getAllByRole('button', { name: /add staff/i }).at(-1)!);

    await waitFor(() => expect(createStaffMember).toHaveBeenCalled());
    expect(vi.mocked(createStaffMember).mock.calls[0][0]).toMatchObject({ rent_annual: 1000000, pension_annual: 240000 });
  });
});
