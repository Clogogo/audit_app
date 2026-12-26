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

describe('Activate your account page', () => {
  beforeEach(() => vi.mocked(resendEmailVerification).mockReset().mockResolvedValue({ message: 'Sent.' }));

  it('says the account is not activated and where the link went', () => {
    open({ email: 'a@b.com' });

    expect(screen.getByText(/not activated yet/i)).toBeInTheDocument();
    expect(screen.getByText('a@b.com')).toBeInTheDocument();
  });

  it('sends the link again to that address', async () => {
    open({ email: 'a@b.com' });
    fireEvent.click(screen.getByRole('button', { name: 'Resend activation email' }));

    await waitFor(() => expect(resendEmailVerification).toHaveBeenCalledWith('a@b.com'));
    expect(await screen.findByRole('status')).toHaveTextContent('Sent.');
  });

  it('asks for the address when opened directly', async () => {
    open();
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'c@d.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Resend activation email' }));

    await waitFor(() => expect(resendEmailVerification).toHaveBeenCalledWith('c@d.com'));
  });
});
