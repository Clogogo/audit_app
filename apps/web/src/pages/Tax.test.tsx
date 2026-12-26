import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Tax } from './Tax';
import { getTaxSummary, getTaxYears } from '../api/client';

vi.mock('../api/client', () => ({ getTaxSummary: vi.fn(), getTaxYears: vi.fn(), exportCITExcel: vi.fn() }));

const summary = {
  year: 2026, start_date: '2026-01-01', end_date: '2026-12-31', period_label: '2026', revenue_by_sector: {},
  other_income: {}, admin_expenses: {}, total_revenue: 150_000_000, total_other_income: 0, total_admin_expenses: 0,
  gross_profit: 0, profit_before_tax: 10_000_000, add_backs: {}, total_add_backs: 0, adjusted_profit: 10_000_000,
  company_size: 'Company', tax_rate: 0.3, tax_payable: 3_000_000, minimum_tax: 0, minimum_tax_applies: false,
  effective_tax_payable: 3_000_000, rules: 'new' as const, development_levy: 400_000, total_payable: 3_400_000,
  fixed_assets: 0, warnings: ['Confirm the limit.'], transaction_count: 1, flagged_categories: [],
};

describe('Tax page rules by period', () => {
  beforeEach(() => {
    vi.mocked(getTaxYears).mockResolvedValue([2026]);
    vi.mocked(getTaxSummary).mockResolvedValue(summary);
  });

  it('shows the levy and warnings, and no minimum tax, under the new rules', async () => {
    render(<Tax />);

    expect(await screen.findByText('Development Levy (4%)')).toBeInTheDocument();
    expect(screen.getByText('Confirm the limit.')).toBeInTheDocument();
    expect(screen.queryByText(/Minimum Tax/)).not.toBeInTheDocument();
  });

  it('keeps minimum tax and hides the levy under the old rules', async () => {
    vi.mocked(getTaxSummary).mockResolvedValue({
      ...summary, rules: 'old', development_levy: 0, total_payable: 3_000_000, warnings: [],
    });
    render(<Tax />);

    expect(await screen.findByText('Minimum Tax (0.5% of turnover)')).toBeInTheDocument();
    expect(screen.queryByText('Development Levy (4%)')).not.toBeInTheDocument();
  });
});
