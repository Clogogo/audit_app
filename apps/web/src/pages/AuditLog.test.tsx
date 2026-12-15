import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { AuditLog } from './AuditLog';

const base = { action: 'login', old_values: null, new_values: null, timestamp: '2026-12-15T09:00:00' };

vi.mock('../api/client', () => ({
  getAuditLog: vi.fn().mockImplementation(() =>
    Promise.resolve([
      { ...base, id: 1, entity_type: 'user', entity_id: 3, entity_name: 'Ada Obi' },
      { ...base, id: 2, entity_type: 'transaction', entity_id: 42, entity_name: null },
    ]),
  ),
}));

describe('AuditLog page', () => {
  it('shows who a user entry is about, and the number for other records', async () => {
    render(<AuditLog />);
    expect(await screen.findByText('Ada Obi')).toBeTruthy();
    expect(screen.getByText('#42')).toBeTruthy();
    expect(screen.queryByText('#3')).toBeNull();
  });
});
