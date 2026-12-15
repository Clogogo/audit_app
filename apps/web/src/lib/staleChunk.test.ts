import { beforeEach, describe, expect, it, vi } from 'vitest';
import { reloadOnStaleChunk } from './staleChunk';

describe('reloadOnStaleChunk', () => {
  beforeEach(() => sessionStorage.clear());

  it('reloads once when a page chunk is gone, then lets the error through', () => {
    const reload = vi.fn();
    reloadOnStaleChunk(reload);

    const first = new Event('vite:preloadError', { cancelable: true });
    window.dispatchEvent(first);
    const second = new Event('vite:preloadError', { cancelable: true });
    window.dispatchEvent(second);

    expect(reload).toHaveBeenCalledTimes(1);
    expect(first.defaultPrevented).toBe(true);
    expect(second.defaultPrevented).toBe(false);
  });
});
