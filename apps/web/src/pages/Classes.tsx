import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BookOpen, Pencil, Plus, UserPlus } from 'lucide-react';
import { autoMatchStudentPayments } from '../api/client';
import type { Class, Student } from '../api/types';
import { cn } from '../lib/utils';
import { ClassDialog } from '../components/enrollment/ClassDialog';
import { ClassSummary } from '../components/enrollment/ClassSummary';
import { StudentDialog } from '../components/enrollment/StudentDialogs';
import { ErrorNote, TermPicker, apiError, useTerms } from '../components/enrollment/shared';
import { findStudents, useClassData } from '../components/enrollment/useClassData';
import { LoadingState, PageHeader, SearchBar } from '../components/shared';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';

// class codes are capitals, so this can't be one
const UNENROLLED = 'unenrolled';

// the title link covers the whole card; anything else clickable sits above it
const cardLink = 'rounded-sm font-semibold after:absolute after:inset-0 after:content-[""] focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring';

export function Classes() {
  const { ready, terms, term, termId, setTermId, termError } = useTerms();
  const { classes, charges, students, roster, types, teachers, loading, error, setError, load } = useClassData(termId, ready);
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState<Class | 'new' | null>(null);
  const [adding, setAdding] = useState(false);
  const [matching, setMatching] = useState(false);
  const [matchNote, setMatchNote] = useState<string | null>(null);

  const autoMatch = async () => {
    setMatching(true);
    setMatchNote(null);
    try {
      const { matched, held_for_review: held } = await autoMatchStudentPayments();
      await load();
      setMatchNote(`Matched ${matched} bank payment${matched !== 1 ? 's' : ''} to students.` +
        (held ? ` ${held} may already have been recorded by hand: check Duplicates.` : ''));
    } catch (err) {
      setError(apiError(err, 'Auto-Match failed.'));
    } finally {
      setMatching(false);
    }
  };

  const codes = new Map(roster.map((r) => [r.student_id, r.class_code]));
  const searching = search.trim();
  const found = findStudents(students, roster, search);
  const inClass = (code?: string) => found.filter((s) => codes.get(s.id) === code);
  const unenrolled = inClass(undefined);
  const shown = classes.filter((c) => !searching || inClass(c.code).length > 0);
  const to = (code: string) => `/enrollment/classes/${code}${searching ? `?q=${encodeURIComponent(searching)}` : ''}`;
  const names = (list: Student[]) => searching && (
    <p className="break-words text-xs font-medium">{list.map((s) => s.name).join(', ')}</p>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        icon={BookOpen}
        title="Classes"
        description="Open a class to see its students and who has paid"
        action={{ label: 'Add class', icon: Plus, onClick: () => setEditing('new') }}
      />
      <div className="flex flex-wrap items-center gap-3">
        <TermPicker terms={terms} value={termId} onChange={setTermId} />
        <div className="min-w-56 flex-1">
          <SearchBar value={search} onChange={setSearch} placeholder="Search name or reference…" resultCount={found.length} />
        </div>
        <Button variant="outline" onClick={autoMatch} disabled={matching} title="Give imported bank payments that carry a student's reference to that student">
          {matching ? 'Matching…' : 'Auto-Match bank payments'}
        </Button>
        <Button variant="outline" onClick={() => setAdding(true)}>
          <UserPlus className="h-3.5 w-3.5" /> Add student
        </Button>
      </div>
      <ErrorNote>{termError ?? error}</ErrorNote>
      {matchNote && <p role="status" className="text-sm text-muted-foreground">{matchNote}</p>}

      {loading ? (
        <LoadingState />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {shown.map((c) => (
            <li key={c.id}>
              <Card className={cn('relative h-full transition-shadow hover:shadow-md', !c.is_active && 'opacity-60')}>
                <CardContent className="space-y-3 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h2 className="truncate"><Link to={to(c.code)} className={cardLink}>{c.name}</Link></h2>
                      <p className="font-mono text-xs text-muted-foreground">{c.code}</p>
                    </div>
                    <Button size="icon" variant="ghost" className="relative z-10" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c)}>
                      <Pencil className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                  <p className="truncate text-xs text-muted-foreground">
                    {c.teacher_name ? `Class teacher: ${c.teacher_name}` : 'No class teacher'}
                  </p>
                  {names(inClass(c.code))}
                  <ClassSummary klass={c} charges={charges} roster={roster} />
                </CardContent>
              </Card>
            </li>
          ))}
          {unenrolled.length > 0 && (
            <li>
              <Card className="relative h-full border-dashed transition-shadow hover:shadow-md">
                <CardContent className="space-y-3 p-4">
                  <h2><Link to={to(UNENROLLED)} className={cardLink}>Not enrolled this term</Link></h2>
                  <p className="text-xs text-muted-foreground">
                    {unenrolled.length} {unenrolled.length === 1 ? 'student' : 'students'} with no class yet
                  </p>
                  {names(unenrolled)}
                </CardContent>
              </Card>
            </li>
          )}
          {searching && found.length === 0 && <li className="text-sm text-muted-foreground">No matching students.</li>}
        </ul>
      )}

      {editing && (
        <ClassDialog
          klass={editing === 'new' ? undefined : editing}
          term={term}
          charges={charges}
          types={types}
          teachers={teachers}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(); }}
        />
      )}
      {adding && (
        <StudentDialog
          onClose={() => setAdding(false)}
          // a new student has no class yet: go where they landed
          onSaved={() => navigate(`/enrollment/classes/${UNENROLLED}`)}
        />
      )}
    </div>
  );
}
