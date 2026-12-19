import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

const { listUsersMock } = vi.hoisted(() => ({ listUsersMock: vi.fn() }));
vi.mock('../api/client', () => ({ listUsers: listUsersMock }));

import { broadcastUsersChanged, usePendingAccounts } from './usePendingAccounts';

const user = (id: number, is_active: boolean) => ({ id, is_active });

describe('usePendingAccounts', () => {
  it('counts inactive accounts', async () => {
    listUsersMock.mockResolvedValue([user(1, true), user(2, false), user(3, false)]);
    const { result } = renderHook(() => usePendingAccounts(true));
    await waitFor(() => expect(result.current).toBe(2));
  });

  it('does not call the API for someone who cannot manage users', () => {
    listUsersMock.mockClear();
    const { result } = renderHook(() => usePendingAccounts(false));
    expect(result.current).toBe(0);
    expect(listUsersMock).not.toHaveBeenCalled();
  });

  it('refreshes when an admin changes a user', async () => {
    listUsersMock.mockResolvedValue([user(1, false)]);
    const { result } = renderHook(() => usePendingAccounts(true));
    await waitFor(() => expect(result.current).toBe(1));

    listUsersMock.mockResolvedValue([user(1, true)]);
    act(() => broadcastUsersChanged());
    await waitFor(() => expect(result.current).toBe(0));
  });
});
