import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { CheckEmail } from './CheckEmail';
import { resendEmailVerification } from '../api/client';

vi.mock('../api/client', () => ({ resendEmailVerification: vi.fn() }));
const notify = { success: vi.fn(), error: vi.fn() };
vi.mock('../hooks', () => ({ useNotification: () => notify }));

const open = (state?: { email: string }) => render(
  <MemoryRouter initialEntries={[{ pathname: '/check-email', state }]}><CheckEmail /></MemoryRouter>,
);

describe('Verify your email page', () => {
  beforeEach(() => vi.mocked(resendEmailVerification).mockReset().mockResolvedValue({ message: 'Sent.' }));

  it('says to verify, where the link went, and what happens next', () => {
    open({ email: 'a@b.com' });

    expect(screen.getByRole('heading', { level: 1, name: /verify your email/i })).toBeInTheDocument();
    expect(screen.getByText('a@b.com')).toBeInTheDocument();
    const steps = screen.getAllByRole('listitem').map((item) => item.textContent);
    expect(steps.join(' | ')).toMatch(/Account created.*Verify your email.*approval/);
    expect(screen.getByText(/spam or junk folder/i)).toBeInTheDocument();
  });

  it('links to sign in and back home', () => {
    open({ email: 'a@b.com' });

    expect(screen.getByRole('link', { name: 'Go to sign in' })).toHaveAttribute('href', '/login');
    expect(screen.getByRole('link', { name: 'Back to home' })).toHaveAttribute('href', '/');
  });

  it('sends the link again to that address', async () => {
    open({ email: 'a@b.com' });
    fireEvent.click(screen.getByRole('button', { name: 'Resend email' }));

    await waitFor(() => expect(resendEmailVerification).toHaveBeenCalledWith('a@b.com'));
    expect(await screen.findByRole('status')).toHaveTextContent('Sent.');
  });

  it('asks for the address when opened directly', async () => {
    open();
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'c@d.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Resend email' }));

    await waitFor(() => expect(resendEmailVerification).toHaveBeenCalledWith('c@d.com'));
  });
});
