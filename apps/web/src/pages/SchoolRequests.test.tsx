import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SchoolRequests } from './SchoolRequests';
import { approveSchoolRequest, listSchoolRequests, rejectSchoolRequest } from '../api/client';
import { confirmDialog } from '../components/AppDialogs';

vi.mock('../api/client', () => ({
  listSchoolRequests: vi.fn(), approveSchoolRequest: vi.fn(), rejectSchoolRequest: vi.fn(),
}));
vi.mock('../components/AppDialogs', () => ({ confirmDialog: vi.fn() }));
const notify = { success: vi.fn(), error: vi.fn() };
vi.mock('../hooks', () => ({ useNotification: () => notify }));

const request = {
  id: 3, name: 'Devine School', requested_at: '2026-12-26T00:54:00', registrant_email: 'head@new.example',
  registrant_name: 'Head Teacher', email_verified: true,
};

describe('School requests page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listSchoolRequests).mockResolvedValue([request]);
    vi.mocked(approveSchoolRequest).mockResolvedValue({ message: 'Approved.' });
    vi.mocked(rejectSchoolRequest).mockResolvedValue({ message: 'Rejected.' });
    vi.mocked(confirmDialog).mockResolvedValue(true);
  });

  it('shows who asked for which school', async () => {
    render(<SchoolRequests />);

    expect(await screen.findByText('Devine School')).toBeInTheDocument();
    expect(screen.getByText('head@new.example')).toBeInTheDocument();
  });

  it('approves after confirming and reloads the list', async () => {
    render(<SchoolRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve Devine School' }));

    await waitFor(() => expect(notify.success).toHaveBeenCalledWith('Approved.'));
    expect(approveSchoolRequest).toHaveBeenCalledWith(3);
    expect(listSchoolRequests).toHaveBeenCalledTimes(2);
  });

  it('does nothing when the owner cancels a rejection', async () => {
    vi.mocked(confirmDialog).mockResolvedValue(false);
    render(<SchoolRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Reject Devine School' }));

    await waitFor(() => expect(confirmDialog).toHaveBeenCalled());
    expect(rejectSchoolRequest).not.toHaveBeenCalled();
  });

  it('cannot approve before the email address is confirmed', async () => {
    vi.mocked(listSchoolRequests).mockResolvedValue([{ ...request, email_verified: false }]);
    render(<SchoolRequests />);

    expect(await screen.findByRole('button', { name: 'Approve Devine School' })).toBeDisabled();
    expect(screen.getByText('Email not confirmed')).toBeInTheDocument();
  });

  it('says when the list cannot be loaded', async () => {
    vi.mocked(listSchoolRequests).mockRejectedValue(new Error('network'));
    render(<SchoolRequests />);

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load school requests');
  });

  it('locks every request while one decision is being saved', async () => {
    vi.mocked(listSchoolRequests).mockResolvedValue([request, { ...request, id: 4, name: 'Other School' }]);
    vi.mocked(approveSchoolRequest).mockReturnValue(new Promise(() => {}));
    render(<SchoolRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve Devine School' }));

    await waitFor(() => expect(approveSchoolRequest).toHaveBeenCalled());
    expect(screen.getByRole('button', { name: 'Approve Other School' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Reject Other School' })).toBeDisabled();
  });

  it('reloads the list when a decision fails, so a handled request disappears', async () => {
    vi.mocked(approveSchoolRequest).mockRejectedValue({ response: { data: { detail: 'Already handled.' } } });
    render(<SchoolRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve Devine School' }));

    await waitFor(() => expect(listSchoolRequests).toHaveBeenCalledTimes(2));
    expect(notify.error).toHaveBeenCalledWith('Already handled.');
  });
});
