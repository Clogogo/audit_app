import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { User } from '../api/types';
import { UserMenu } from './UserMenu';

const user: User = {
  id: 1,
  email: 'ada@school.test',
  full_name: 'Ada Obi',
  is_active: true,
  role: { id: 1, name: 'Accountant', permissions: [] } as unknown as User['role'],
  created_at: '2026-01-01T00:00:00Z',
};

const open = () => fireEvent.click(screen.getByRole('button', { name: /^Account menu for/ }));

describe('UserMenu', () => {
  it('shows initials and reveals the profile and logout when opened', () => {
    const onLogout = vi.fn();
    render(<UserMenu user={user} onLogout={onLogout} />);

    expect(screen.getByRole('button', { name: /^Account menu for/ })).toHaveTextContent('AO');
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument();

    open();
    expect(screen.getByText('ada@school.test')).toBeInTheDocument();
    expect(screen.getByText('Accountant')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Log out' }));
    expect(onLogout).toHaveBeenCalledOnce();
  });

  it('closes on Escape, on a click outside and when focus leaves', () => {
    render(<><UserMenu user={user} onLogout={() => {}} /><button type="button">elsewhere</button></>);
    const elsewhere = screen.getByRole('button', { name: 'elsewhere' });
    const gone = () => expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument();

    open();
    fireEvent.keyDown(document, { key: 'Escape' });
    gone();
    expect(screen.getByRole('button', { name: /^Account menu for/ })).toHaveFocus();

    open();
    fireEvent.pointerDown(elsewhere);
    gone();

    open();
    fireEvent.focusOut(screen.getByRole('button', { name: 'Log out' }), { relatedTarget: elsewhere });
    gone();
  });

  it('falls back to the email when there is no name', () => {
    render(<UserMenu user={{ ...user, full_name: undefined, role: null }} onLogout={() => {}} />);
    expect(screen.getByRole('button', { name: /^Account menu for/ })).toHaveTextContent('A');
  });
});
