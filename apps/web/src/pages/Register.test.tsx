import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { Register } from './Register';

const register = vi.fn().mockResolvedValue(undefined);
const navigate = vi.fn();
const notify = { success: vi.fn(), error: vi.fn() };

vi.mock('../contexts/AuthContext', () => ({ useAuth: () => ({ register }) }));
vi.mock('../hooks', () => ({ useNotification: () => notify }));
vi.mock('react-router-dom', () => ({
  useNavigate: () => navigate,
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
}));

describe('Register page', () => {
  it('goes to the activate-your-account page instead of showing a notification', async () => {
    render(<Register />);
    fireEvent.change(screen.getByLabelText(/School Name/), { target: { value: 'MLS' } });
    fireEvent.change(screen.getByLabelText(/Email/), { target: { value: 'new@example.com' } });
    fireEvent.change(screen.getByLabelText(/Password/), { target: { value: 'secret123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));

    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/check-email', { state: { email: 'new@example.com' } }));
    expect(notify.success).not.toHaveBeenCalled();
  });
});
