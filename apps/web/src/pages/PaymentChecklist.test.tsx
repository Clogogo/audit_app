import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getPaymentChecklist, uploadReceipt } from '../api/client';
import { PaymentChecklist } from './PaymentChecklist';

vi.mock('../api/client', () => ({
  getTerms: vi.fn(async () => [{ id: 1, name: 'First Term', start_date: '2026-09-01', end_date: '2026-12-31' }]),
  getPaymentChecklist: vi.fn(),
  uploadReceipt: vi.fn(async () => ({ receipt_number: '000124' })),
  getReceiptPhoto: vi.fn(),
}));

const base = { date: '2026-09-10', description: 'Transfer', class_code: 'N1', student_id: 1, verified: true };
const rows = [
  { ...base, transaction_id: 1, amount: 25000, payment_id: 11, student_name: 'Ada Obi', receipt_number: null, complete: false },
  { ...base, transaction_id: 2, amount: 500, payment_id: null, student_id: null, student_name: null, class_code: null, receipt_number: null, complete: false },
  { ...base, transaction_id: 3, amount: 30000, payment_id: 13, student_name: 'Bola Ade', receipt_number: '000123', complete: true },
];

const page = () => render(<MemoryRouter><PaymentChecklist /></MemoryRouter>);
const card = async (name: string) => (await screen.findByText(name)).closest('li') as HTMLElement;

describe('Payment checklist', () => {
  beforeEach(() => {
    vi.mocked(getPaymentChecklist).mockReset().mockResolvedValue(rows);
    vi.mocked(uploadReceipt).mockClear();
  });

  it('shows what each unfinished payment still needs, hiding finished ones', async () => {
    page();

    const ada = await card('Ada Obi');
    expect(within(ada).getByLabelText('Verified in account: yes')).toBeInTheDocument();
    expect(within(ada).getByLabelText('Student assigned: yes')).toBeInTheDocument();
    expect(within(ada).getByLabelText('Receipt uploaded: no')).toBeInTheDocument();
    const unknown = await card('No student yet');
    expect(within(unknown).getByLabelText('Student assigned: no')).toBeInTheDocument();
    expect(within(unknown).queryByRole('button', { name: /receipt/i })).toBeNull();
    expect(screen.queryByText('Bola Ade')).toBeNull();
    expect(getPaymentChecklist).toHaveBeenCalledWith(1);

    fireEvent.click(screen.getByRole('button', { name: 'All (3)' }));
    expect(screen.getByText('Bola Ade')).toBeInTheDocument();
  });

  it('uploads a receipt only once the student on it is confirmed', async () => {
    page();
    fireEvent.click(within(await card('Ada Obi')).getByRole('button', { name: 'Upload receipt' }));

    const photo = new File(['x'], 'receipt.jpg', { type: 'image/jpeg' });
    fireEvent.change(screen.getByLabelText('Receipt number'), { target: { value: '000124' } });
    fireEvent.change(screen.getByLabelText('Photo of the receipt'), { target: { files: [photo] } });
    const save = screen.getByRole('button', { name: 'Save receipt' });
    expect(save).toBeDisabled();

    fireEvent.click(screen.getByRole('checkbox', { name: 'The receipt is for Ada Obi' }));
    fireEvent.click(save);

    await waitFor(() => expect(uploadReceipt).toHaveBeenCalledWith(11, '000124', photo));
    await waitFor(() => expect(getPaymentChecklist).toHaveBeenCalledTimes(2));
  });

  it('keeps the form open and says why when the upload is refused', async () => {
    vi.mocked(uploadReceipt).mockRejectedValueOnce({ response: { data: { detail: 'Receipt 000123 is already used for another payment' } } });
    page();
    fireEvent.click(within(await card('Ada Obi')).getByRole('button', { name: 'Upload receipt' }));
    fireEvent.change(screen.getByLabelText('Receipt number'), { target: { value: '000123' } });
    fireEvent.change(screen.getByLabelText('Photo of the receipt'), { target: { files: [new File(['x'], 'r.jpg', { type: 'image/jpeg' })] } });
    fireEvent.click(screen.getByRole('checkbox', { name: 'The receipt is for Ada Obi' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save receipt' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('already used');
    expect(screen.getByLabelText('Receipt number')).toHaveValue('000123');
  });
});
