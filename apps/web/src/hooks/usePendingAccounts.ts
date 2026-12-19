import { useEffect, useState } from 'react';
import { listUsers } from '../api/client';

const CHANGED_EVENT = 'users-changed';
const REFRESH_MS = 60_000;

/** Tell every mounted usePendingAccounts to re-count (call after enabling/disabling a user). */
export function broadcastUsersChanged() {
  window.dispatchEvent(new Event(CHANGED_EVENT));
}

/** How many accounts are inactive: new registrations waiting for an admin, plus any an admin disabled. */
export function usePendingAccounts(enabled: boolean): number {
  const [count, setCount] = useState(0);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    const load = () =>
      listUsers()
        .then((users) => { if (!cancelled) setCount(users.filter((u) => !u.is_active).length); })
        .catch(() => { /* a badge is optional — keep the last count */ });
    load();
    const timer = setInterval(load, REFRESH_MS);
    window.addEventListener(CHANGED_EVENT, load);
    return () => {
      cancelled = true;
      clearInterval(timer);
      window.removeEventListener(CHANGED_EVENT, load);
    };
  }, [enabled]);

  return enabled ? count : 0;
}
