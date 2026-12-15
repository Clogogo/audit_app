import { useEffect, useState, type FormEvent } from 'react';
import { BookMarked, Pencil, Plus, Trash2 } from 'lucide-react';
import { deleteLibraryBook, getBookLoans, getLibraryBooks, getLibraryClasses, getLibraryTeachers, issueBook, returnBook, saveLibraryBook } from '../api/client';
import type { BookLoan, LibraryBook, LibraryTeacher } from '../api/types';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { apiError } from '../components/enrollment/shared';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../components/ui/dialog';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';

type Editing = { kind: 'book'; book?: LibraryBook } | { kind: 'lend'; book: LibraryBook } | null;

function BookForm({ book, classes, onSave }: { book?: LibraryBook; classes: string[]; onSave: (run: () => Promise<unknown>) => void }) {
  const [form, setForm] = useState({
    title: book?.title ?? '',
    subject: book?.subject ?? '',
    class_level: book?.class_level ?? '',
    copies: String(book?.copies ?? 1),
  });
  const field = (key: keyof typeof form, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <div className="space-y-1">
      <Label htmlFor={key}>{label}</Label>
      <Input id={key} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} {...props} />
    </div>
  );
  // A book saved before its class was renamed or closed keeps what it says.
  const choices = form.class_level && !classes.includes(form.class_level) ? [...classes, form.class_level] : classes;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSave(() =>
      saveLibraryBook(
        { title: form.title, subject: form.subject || null, class_level: form.class_level || null, copies: Number(form.copies) },
        book?.id,
      ),
    );
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      {field('title', 'Title', { required: true, maxLength: 200 })}
      {field('subject', 'Subject', { maxLength: 100 })}
      <div className="space-y-1">
        <Label htmlFor="class_level">Class</Label>
        <select id="class_level" value={form.class_level} onChange={(e) => setForm({ ...form, class_level: e.target.value })} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
          <option value="">No particular class</option>
          {choices.map((name) => <option key={name} value={name}>{name}</option>)}
        </select>
      </div>
      {field('copies', 'Copies owned', { type: 'number', min: 0, required: true })}
      <Button type="submit" className="w-full">Save</Button>
    </form>
  );
}

function LendForm({ book, teachers, onSave }: { book: LibraryBook; teachers: LibraryTeacher[]; onSave: (run: () => Promise<unknown>) => void }) {
  const [staffId, setStaffId] = useState('');
  const [quantity, setQuantity] = useState('1');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSave(() => issueBook({ book_id: book.id, staff_id: Number(staffId), quantity: Number(quantity) }));
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-sm text-muted-foreground">{book.title} · {book.available} available</p>
      <div className="space-y-1">
        <Label htmlFor="teacher">Teacher</Label>
        <select id="teacher" required value={staffId} onChange={(e) => setStaffId(e.target.value)} className="h-9 w-full rounded-md border bg-background px-3 text-sm">
          <option value="">Choose a teacher</option>
          {teachers.map((t) => <option key={t.id} value={t.id}>{t.full_name}</option>)}
        </select>
        {teachers.length === 0 && <p className="text-xs text-muted-foreground">Add teachers in the Staff Directory first.</p>}
      </div>
      <div className="space-y-1">
        <Label htmlFor="quantity">Number of copies</Label>
        <Input id="quantity" type="number" min={1} required value={quantity} onChange={(e) => setQuantity(e.target.value)} />
      </div>
      <Button type="submit" className="w-full">Lend</Button>
    </form>
  );
}

export function Library() {
  const [books, setBooks] = useState<LibraryBook[]>([]);
  const [loans, setLoans] = useState<BookLoan[]>([]);
  const [teachers, setTeachers] = useState<LibraryTeacher[]>([]);
  const [classes, setClasses] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Editing>(null);
  const [deleting, setDeleting] = useState<LibraryBook | null>(null);
  const [showReturned, setShowReturned] = useState(false);

  const load = () =>
    Promise.all([getLibraryBooks(), getBookLoans(), getLibraryTeachers(), getLibraryClasses()])
      .then(([b, l, t, c]) => {
        setClasses(c);
        setBooks(b);
        setLoans(l);
        setTeachers(t);
      })
      .catch((err) => setError(apiError(err, 'Could not load the library.')))
      .finally(() => setLoading(false));

  useEffect(() => { load(); }, []);

  const run = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      setEditing(null);
      await load();
    } catch (err) {
      setError(apiError(err, 'That did not save. Please try again.'));
    }
  };

  const open = (next: Editing) => { setError(null); setEditing(next); };
  const visibleLoans = loans.filter((l) => showReturned || !l.returned_on);
  const alert = error && <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold">
            <BookMarked className="h-6 w-6 text-primary" />
            Library
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">School textbooks and which teacher has them.</p>
        </div>
        <Button onClick={() => open({ kind: 'book' })}><Plus className="mr-1 h-4 w-4" />Add textbook</Button>
      </div>

      {!editing && alert}

      <Card>
        <CardHeader><CardTitle>Textbooks</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          {loading ? <p className="text-muted-foreground">Loading...</p> : books.length === 0 ? (
            <p className="text-muted-foreground">No textbooks yet.</p>
          ) : (
            <table className="w-full min-w-[560px] text-sm">
              <thead className="text-left text-muted-foreground">
                <tr><th className="py-2">Title</th><th>Subject</th><th>Class</th><th>Available</th><th className="sr-only">Actions</th></tr>
              </thead>
              <tbody className="divide-y">
                {books.map((b) => (
                  <tr key={b.id}>
                    <td className="py-2 font-medium">{b.title}</td>
                    <td>{b.subject ?? '—'}</td>
                    <td>{b.class_level ?? '—'}</td>
                    <td className="tabular-nums">{`${b.available} of ${b.copies}`}</td>
                    <td className="space-x-1 whitespace-nowrap text-right">
                      <Button size="sm" variant="outline" aria-label={`Lend ${b.title}`} disabled={b.available < 1} onClick={() => open({ kind: 'lend', book: b })}>Lend</Button>
                      <Button size="sm" variant="ghost" aria-label={`Edit ${b.title}`} onClick={() => open({ kind: 'book', book: b })}><Pencil className="h-4 w-4" /></Button>
                      <Button size="sm" variant="ghost" aria-label={`Delete ${b.title}`} onClick={() => setDeleting(b)}><Trash2 className="h-4 w-4" /></Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
          <CardTitle>{showReturned ? 'All lending records' : 'With teachers'}</CardTitle>
          <Button size="sm" variant="outline" aria-pressed={showReturned} onClick={() => setShowReturned((v) => !v)}>
            {showReturned ? 'Hide returned' : 'Show returned'}
          </Button>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {visibleLoans.length === 0 ? <p className="text-muted-foreground">No books are out.</p> : (
            <table className="w-full min-w-[560px] text-sm">
              <thead className="text-left text-muted-foreground">
                <tr><th className="py-2">Teacher</th><th>Textbook</th><th>Copies</th><th>Given out</th><th>Returned</th></tr>
              </thead>
              <tbody className="divide-y">
                {visibleLoans.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 font-medium">{l.teacher_name}</td>
                    <td>{l.book_title}</td>
                    <td className="tabular-nums">{l.quantity}</td>
                    <td>{l.issued_on}</td>
                    <td>{l.returned_on ?? <Button size="sm" variant="outline" onClick={() => run(() => returnBook(l.id))}>Mark returned</Button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <Dialog open={editing !== null} onOpenChange={(o) => { if (!o) open(null); }}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{editing?.kind === 'lend' ? 'Lend to a teacher' : editing?.book ? 'Edit textbook' : 'Add textbook'}</DialogTitle>
          </DialogHeader>
          {alert}
          {editing?.kind === 'book' && <BookForm book={editing.book} classes={classes} onSave={run} />}
          {editing?.kind === 'lend' && <LendForm book={editing.book} teachers={teachers} onSave={run} />}
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        title="Delete textbook?"
        description={`${deleting?.title ?? ''} will be removed. A textbook with lending records cannot be deleted.`}
        confirmLabel="Delete"
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          const id = deleting!.id;
          setDeleting(null);
          run(() => deleteLibraryBook(id));
        }}
      />
    </div>
  );
}
