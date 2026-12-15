import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SystemLog } from './SystemLog';
import { getSystemLog } from '../api/client';

vi.mock('../api/client', () => ({ getSystemLog: vi.fn() }));

const entry = {
  id: 1,
  level: 'ERROR',
  source: 'routers.auth',
  message: 'Failed to send welcome email',
  detail: 'File "auth.py", line 82\nTimeoutError',
  timestamp: '2026-12-15T09:00:00',
};

describe('SystemLog page', () => {
  beforeEach(() => {
    vi.mocked(getSystemLog).mockReset();
  });

  it('lists entries with their detail', async () => {
    vi.mocked(getSystemLog).mockResolvedValue([entry]);
    render(<SystemLog />);
    expect(await screen.findByText('Failed to send welcome email')).toBeTruthy();
    expect(screen.getByText(/TimeoutError/)).toBeTruthy();
  });

  it('asks the server again for one level', async () => {
    vi.mocked(getSystemLog).mockResolvedValue([]);
    render(<SystemLog />);
    fireEvent.click(await screen.findByRole('button', { name: 'Errors' }));
    expect(await screen.findByText('Nothing has been logged.')).toBeTruthy();
    expect(getSystemLog).toHaveBeenLastCalledWith({ level: 'ERROR' });
  });

  it('loads older entries after a full page', async () => {
    const page = Array.from({ length: 200 }, (_, i) => ({ ...entry, id: 300 - i, message: `entry ${300 - i}`, detail: null }));
    vi.mocked(getSystemLog).mockResolvedValueOnce(page).mockResolvedValueOnce([{ ...entry, id: 100, message: 'the oldest' }]);
    render(<SystemLog />);
    fireEvent.click(await screen.findByRole('button', { name: 'Load older' }));
    expect(await screen.findByText('the oldest')).toBeTruthy();
    expect(screen.getByText('entry 300')).toBeTruthy();
    expect(getSystemLog).toHaveBeenLastCalledWith({ level: undefined, before_id: 101 });
    expect(screen.queryByRole('button', { name: 'Load older' })).toBeNull();
  });

  it('says so when it cannot load', async () => {
    vi.mocked(getSystemLog).mockRejectedValue(new Error('down'));
    render(<SystemLog />);
    expect((await screen.findByRole('alert')).textContent).toContain('Could not load the system log');
  });
});
