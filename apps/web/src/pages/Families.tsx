import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Plus, Users } from 'lucide-react';
import { FamilyDialog } from '../components/enrollment/FamilyDialog';
import { ErrorNote, TermPicker, money, useTerms } from '../components/enrollment/shared';
import { useFamilies } from '../components/enrollment/useFamilies';
import { LoadingState, PageHeader, SearchBar } from '../components/shared';
import { Badge } from '../components/ui/badge';
import { Card, CardContent } from '../components/ui/card';

export function Families() {
  const { ready, terms, termId, setTermId, termError } = useTerms();
  const { families, balances, students, loading, error } = useFamilies(termId, ready);
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [adding, setAdding] = useState(false);

  const query = search.trim().toLowerCase();
  const names = new Map(students.map((s) => [s.id, s.name]));
  const shown = families.filter((f) =>
    `${f.name} ${f.guardian_name ?? ''} ${f.student_ids.map((id) => names.get(id)).join(' ')}`.toLowerCase().includes(query));

  return (
    <div className="space-y-6">
      <PageHeader icon={Users} title="Families" description="Parents who pay for more than one student"
        action={{ label: 'Add family', icon: Plus, onClick: () => setAdding(true) }} />
      <div className="flex flex-wrap items-center gap-3">
        <TermPicker terms={terms} value={termId} onChange={setTermId} />
        <div className="min-w-56 flex-1">
          <SearchBar value={search} onChange={setSearch} placeholder="Search family or student…" resultCount={shown.length} />
        </div>
      </div>
      <ErrorNote>{termError ?? error}</ErrorNote>

      {loading ? (
        <LoadingState />
      ) : shown.length === 0 ? (
        <p className="text-sm text-muted-foreground">{query ? 'No matching families.' : 'No families yet.'}</p>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {shown.map((f) => {
            const balance = balances.find((b) => b.id === f.id);
            return (
              <li key={f.id}>
                <Card className="relative h-full transition-shadow hover:shadow-md">
                  <CardContent className="space-y-2 p-4">
                    <h2 className="truncate">
                      <Link to={`/enrollment/families/${f.id}`} className='rounded-sm font-semibold after:absolute after:inset-0 after:content-[""] focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring'>
                        {f.name}
                      </Link>
                    </h2>
                    <p className="break-words text-xs text-muted-foreground">{f.student_ids.map((id) => names.get(id)).join(', ')}</p>
                    {balance && (
                      <>
                        {balance.owing > 0
                          ? <Badge variant="outline" className="tabular-nums">{money(balance.owing)} owing</Badge>
                          : balance.total_due > 0 && <Badge variant="income">Paid up</Badge>}
                        <p className="text-xs text-muted-foreground tabular-nums">{money(balance.paid)} of {money(balance.total_due)} paid this term</p>
                      </>
                    )}
                  </CardContent>
                </Card>
              </li>
            );
          })}
        </ul>
      )}

      {adding && (
        <FamilyDialog students={students} families={families} onClose={() => setAdding(false)}
          onSaved={(family) => navigate(`/enrollment/families/${family.id}`)} />
      )}
    </div>
  );
}
