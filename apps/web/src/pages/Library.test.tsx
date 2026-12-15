import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Library } from './Library';
import * as api from '../api/client';

vi.mock('../api/client', () => ({
  getLibraryBooks: vi.fn(),
  getBookLoans: vi.fn(),
  getLibraryTeachers: vi.fn(),
  getLibraryClasses: vi.fn(),
  saveLibraryBook: vi.fn(),
  deleteLibraryBook: vi.fn(),
  issueBook: vi.fn(),
  returnBook: vi.fn(),
}));

const book = { id: 1, title: 'New General Mathematics', subject: 'Mathematics', class_level: 'JSS 1', copies: 3, on_loan: 1, available: 2 };
const loan = { id: 7, book_id: 1, book_title: book.title, teacher_name: 'Ada Obi', quantity: 1, issued_on: '2026-12-01', returned_on: null };

describe('Library page', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.getLibraryBooks).mockResolvedValue([book]);
    vi.mocked(api.getBookLoans).mockResolvedValue([loan]);
    vi.mocked(api.getLibraryTeachers).mockResolvedValue([{ id: 4, full_name: 'Ada Obi' }]);
    vi.mocked(api.getLibraryClasses).mockResolvedValue(['Primary 1', 'JSS 1']);
  });

  it('shows the textbooks and who holds them', async () => {
    render(<Library />);
    expect(await screen.findByText('2 of 3')).toBeTruthy();
    expect(screen.getByText('Ada Obi')).toBeTruthy();
  });

  it('adds a textbook', async () => {
    vi.mocked(api.saveLibraryBook).mockResolvedValue(book);
    render(<Library />);
    fireEvent.click(await screen.findByRole('button', { name: 'Add textbook' }));
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Basic Science' } });
    fireEvent.change(screen.getByLabelText('Class'), { target: { value: 'Primary 1' } });
    fireEvent.change(screen.getByLabelText('Copies owned'), { target: { value: '5' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() =>
      expect(api.saveLibraryBook).toHaveBeenCalledWith({ title: 'Basic Science', subject: null, class_level: 'Primary 1', copies: 5 }, undefined),
    );
  });

  it('lends a textbook to a teacher and shows why when it is refused', async () => {
    vi.mocked(api.issueBook).mockRejectedValue({ response: { data: { detail: 'Only 2 copies are available' } } });
    render(<Library />);
    fireEvent.click(await screen.findByRole('button', { name: `Lend ${book.title}` }));
    fireEvent.change(screen.getByLabelText('Teacher'), { target: { value: '4' } });
    fireEvent.change(screen.getByLabelText('Number of copies'), { target: { value: '9' } });
    fireEvent.click(screen.getByRole('button', { name: 'Lend' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Only 2 copies are available');
    expect(api.issueBook).toHaveBeenCalledWith({ book_id: 1, staff_id: 4, quantity: 9 });
  });

  it('keeps a class that is no longer in the list when editing', async () => {
    vi.mocked(api.getLibraryBooks).mockResolvedValue([{ ...book, class_level: 'Old class' }]);
    render(<Library />);
    fireEvent.click(await screen.findByRole('button', { name: `Edit ${book.title}` }));
    expect((screen.getByLabelText('Class') as HTMLSelectElement).value).toBe('Old class');
  });

  it('records a return', async () => {
    vi.mocked(api.returnBook).mockResolvedValue({ ...loan, returned_on: '2026-12-15' });
    render(<Library />);
    fireEvent.click(await screen.findByRole('button', { name: 'Mark returned' }));
    await waitFor(() => expect(api.returnBook).toHaveBeenCalledWith(7));
  });
});
