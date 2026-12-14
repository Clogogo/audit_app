import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { api } from '../../pages/classFixtures';
import { useClassData } from './useClassData';

vi.mock('../../api/client', async () => (await import('../../pages/classFixtures')).api);

const show = async () => {
  const hook = renderHook(({ term }) => useClassData(term, true), { initialProps: { term: 1 } });
  await waitFor(() => expect(hook.result.current.loading).toBe(false));
  return hook;
};

describe('useClassData', () => {
  it('stays on the chosen term when a reload from the earlier one finishes late', async () => {
    const hook = await show();
    const reloadFromBefore = hook.result.current.load;
    hook.rerender({ term: 2 });
    await waitFor(() => expect(hook.result.current.loading).toBe(false));
    api.listCharges.mockClear();

    await act(() => reloadFromBefore());

    expect(hook.result.current.loading).toBe(false);
    expect(api.listCharges).toHaveBeenCalledWith(2);
  });

  it("drops the earlier term's students when the chosen term fails to load", async () => {
    const hook = await show();
    api.listCharges.mockRejectedValueOnce(new Error('offline'));
    hook.rerender({ term: 2 });
    await waitFor(() => expect(hook.result.current.error).toBeTruthy());

    expect(hook.result.current.roster).toEqual([]);
    expect(hook.result.current.charges).toEqual([]);
    expect(hook.result.current.students).toEqual([]);
  });
});
