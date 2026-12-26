import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { VerifyEmail } from './VerifyEmail';
import { verifyEmail } from '../api/client';

vi.mock('../api/client', () => ({ verifyEmail: vi.fn() }));

describe('Verify email page', () => {
  it('sends the password chosen at sign-up with the link', async () => {
    vi.mocked(verifyEmail).mockResolvedValue({ message: 'Email verified.' });
    render(<MemoryRouter initialEntries={['/verify-email?token=abc']}><VerifyEmail /></MemoryRouter>);

    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'school-password-123' } });
    fireEvent.click(screen.getByRole('button', { name: /confirm email address/i }));

    await waitFor(() => expect(verifyEmail).toHaveBeenCalledWith('abc', 'school-password-123'));
    expect(await screen.findByRole('status')).toHaveTextContent('Email verified.');
  });

  it('submits with Enter, like any sign-in form', () => {
    render(<MemoryRouter initialEntries={['/verify-email?token=abc']}><VerifyEmail /></MemoryRouter>);

    expect(screen.getByRole('button', { name: /confirm email address/i })).toHaveAttribute('type', 'submit');
  });
});
