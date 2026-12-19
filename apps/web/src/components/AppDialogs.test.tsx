import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { AppDialogs, confirmDialog, dismissConfirmations } from './AppDialogs';

const ask = (message: string, options?: Parameters<typeof confirmDialog>[1]) => {
  let answer!: Promise<boolean>;
  act(() => { answer = confirmDialog(message, options); });
  return answer;
};

describe('AppDialogs', () => {
  it('answers a confirmation with the button that was pressed', async () => {
    render(<AppDialogs />);

    const yes = ask('Deduct the money?', { title: 'Add deduction', confirmLabel: 'Deduct' });
    expect(screen.getByRole('dialog')).toHaveTextContent('Deduct the money?');
    fireEvent.click(screen.getByRole('button', { name: 'Deduct' }));
    await expect(yes).resolves.toBe(true);

    const no = ask('Again?');
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await expect(no).resolves.toBe(false);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('treats Escape as cancel', async () => {
    render(<AppDialogs />);
    const answer = ask('Sure?');

    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });

    await expect(answer).resolves.toBe(false);
  });

  it('shows every window.alert in the app, one at a time, with only an OK button', async () => {
    const native = window.alert;
    const { unmount } = render(<AppDialogs />);

    act(() => { window.alert('First notice'); window.alert('Second notice'); });

    expect(screen.getByRole('dialog')).toHaveTextContent('First notice');
    expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'OK' }));
    await waitFor(() => expect(screen.getByRole('dialog')).toHaveTextContent('Second notice'));
    fireEvent.click(screen.getByRole('button', { name: 'OK' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    unmount();
    expect(window.alert).toBe(native);
  });

  it('cancels a pending confirmation when its page goes away, but keeps notices', async () => {
    render(<AppDialogs />);
    const answer = ask('Deduct?');
    act(() => { window.alert('Saved'); });

    act(() => dismissConfirmations());

    await expect(answer).resolves.toBe(false);
    expect(screen.getByRole('dialog')).toHaveTextContent('Saved');
  });
});
