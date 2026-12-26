import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SchoolDecisions } from './SchoolDecisions';
import { listSchoolDecisions } from '../api/client';

vi.mock('../api/client', () => ({ listSchoolDecisions: vi.fn() }));

const decision = {
  id: 2, school_name: 'Gone Academy', registrant_email: 'gone@new.example', decision: 'rejected' as const,
  decided_by: 'owner@app.example', decided_at: '2026-12-26T09:18:00',
};

describe('School decision history page', () => {
  beforeEach(() => {
    vi.mocked(listSchoolDecisions).mockReset().mockResolvedValue([decision]);
  });

  it('shows what was decided, for whom and by whom', async () => {
    render(<SchoolDecisions />);

    expect(await screen.findByText('Gone Academy')).toBeInTheDocument();
    expect(screen.getByText('Rejected')).toBeInTheDocument();
    expect(screen.getByText('gone@new.example')).toBeInTheDocument();
    expect(screen.getByText('owner@app.example')).toBeInTheDocument();
  });

  it('says when nothing has been decided yet', async () => {
    vi.mocked(listSchoolDecisions).mockResolvedValue([]);
    render(<SchoolDecisions />);

    expect(await screen.findByText('No decisions recorded yet.')).toBeInTheDocument();
  });

  it('says when the history cannot be loaded', async () => {
    vi.mocked(listSchoolDecisions).mockRejectedValue(new Error('network'));
    render(<SchoolDecisions />);

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the decision history');
  });
});
