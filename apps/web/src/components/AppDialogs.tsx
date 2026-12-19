import { useEffect, useSyncExternalStore } from 'react';
import { ConfirmDialog } from './ConfirmDialog';

// One place for every pop-up: confirmDialog() in place of window.confirm, and
// window.alert is redirected here, so no browser-native box is left.

interface ConfirmOptions {
  title?: string;
  confirmLabel?: string;
  destructive?: boolean;
}

interface DialogRequest extends ConfirmOptions {
  message: string;
  notice: boolean;
  resolve: (ok: boolean) => void;
}

let queue: readonly DialogRequest[] = [];
const listeners = new Set<() => void>();

function setQueue(next: readonly DialogRequest[]): void {
  queue = next;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

function open(message: string, notice: boolean, options: ConfirmOptions = {}): Promise<boolean> {
  return new Promise((resolve) => setQueue([...queue, { ...options, message, notice, resolve }]));
}

export function confirmDialog(message: string, options?: ConfirmOptions): Promise<boolean> {
  return open(message, false, options);
}

/** Cancel pending confirmations (notices stay): the page that asked is gone, so nothing should act on the answer. */
export function dismissConfirmations(): void {
  queue.filter((request) => !request.notice).forEach((request) => request.resolve(false));
  setQueue(queue.filter((request) => request.notice));
}

export function AppDialogs() {
  const current = useSyncExternalStore(subscribe, () => queue[0]);

  useEffect(() => {
    const native = window.alert;
    window.alert = (message?: unknown) => { void open(String(message ?? ''), true); };
    return () => {
      window.alert = native;
      queue.forEach((request) => request.resolve(false));
      setQueue([]);
    };
  }, []);

  if (!current) return null;

  const settle = (ok: boolean) => {
    current.resolve(ok);
    setQueue(queue.slice(1));
  };

  return (
    <ConfirmDialog
      open
      title={current.title ?? (current.notice ? 'Notice' : 'Please confirm')}
      description={current.message}
      confirmLabel={current.notice ? 'OK' : current.confirmLabel}
      variant={current.destructive ? 'destructive' : 'default'}
      hideCancel={current.notice}
      onConfirm={() => settle(true)}
      onCancel={() => settle(false)}
    />
  );
}
