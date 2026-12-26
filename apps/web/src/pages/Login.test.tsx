import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Login } from './Login';

const login = vi.fn();
const navigate = vi.fn();
const notify = { success: vi.fn(), error: vi.fn() };

vi.mock('../contexts/AuthContext', () => ({ useAuth: () => ({ login }) }));
vi.mock('../hooks', () => ({ useNotification: () => notify }));
vi.mock('react-router-dom', () => ({
  useNavigate: () => navigate,
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
}));

const signIn = () => {
  render(<Login />);
  fireEvent.change(screen.getByLabelText(/Email/), { target: { value: 'a@b.com' } });
  fireEvent.change(screen.getByLabelText(/Password/), { target: { value: 'secret123' } });
  fireEvent.click(screen.getByRole('button', { name: /Sign In/ }));
};

describe('Login page notifications', () => {
  beforeEach(() => vi.clearAllMocks());

  it('welcomes the user back without emoji and goes home', async () => {
    login.mockResolvedValue(undefined);
    signIn();
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/'));
    expect(notify.success).toHaveBeenCalledWith('Welcome back');
  });

  it('reports wrong credentials in plain words', async () => {
    login.mockRejectedValue({ response: { status: 401 } });
    signIn();
    await waitFor(() => expect(notify.error).toHaveBeenCalledWith('Incorrect email or password'));
  });

  it('reports a network failure', async () => {
    login.mockRejectedValue(new Error('network'));
    signIn();
    await waitFor(() => expect(notify.error).toHaveBeenCalledWith('Couldn’t sign in. Check your connection and try again.'));
  });

  it('sends an unactivated account to the activate page without a notification', async () => {
    login.mockRejectedValue({ response: { status: 403, data: { detail: 'Verify your email address before signing in.' } } });
    signIn();
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/check-email', { state: { email: 'a@b.com' } }));
    expect(notify.error).not.toHaveBeenCalled();
  });

  it('still explains a wait for administrator approval on the sign-in page', async () => {
    const detail = 'Your account is not active yet. Ask a school administrator to enable it.';
    login.mockRejectedValue({ response: { status: 403, data: { detail } } });
    signIn();
    await waitFor(() => expect(notify.error).toHaveBeenCalledWith(detail));
    expect(navigate).not.toHaveBeenCalled();
  });
});
