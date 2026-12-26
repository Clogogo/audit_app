import { useEffect, useRef, useState } from 'react';
import { ChevronDown, LogOut } from 'lucide-react';
import type { User } from '../api/types';
import type { SchoolContext } from '../api/client';
import { cn } from '../lib/utils';

interface UserMenuProps {
  user: User | null;
  onLogout: () => void;
  schools?: SchoolContext[];
  activeSchoolId?: number | null;
  onSelectSchool?: (schoolId: number) => void;
}

function initials(name: string): string {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase()).join('');
}

function Avatar({ text, className }: { text: string; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'flex shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground',
        className,
      )}
    >
      {text}
    </span>
  );
}

export function UserMenu({
  user, onLogout, schools = [], activeSchoolId = null, onSelectSchool,
}: UserMenuProps) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const name = user?.full_name?.trim() || 'User';
  const letters = initials(user?.full_name?.trim() || user?.email || 'User');

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: Event) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  return (
    <div
      ref={root}
      className="relative"
      onBlur={(e) => {
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node)) setOpen(false);
      }}
    >
      <button
        ref={trigger}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={`Account menu for ${name}`}
        aria-expanded={open}
        className="flex items-center gap-2 rounded-full border border-input p-1 pr-2 transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Avatar text={letters} className="h-7 w-7" />
        <span className="hidden max-w-[10rem] truncate text-sm font-medium sm:block">{name}</span>
        <ChevronDown
          className={cn('h-3.5 w-3.5 text-muted-foreground transition-transform motion-reduce:transition-none', open && 'rotate-180')}
        />
      </button>

      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border bg-card p-1.5 text-card-foreground shadow-lg">
          <div className="flex items-center gap-3 px-2.5 py-3">
            <Avatar text={letters} className="h-10 w-10 text-sm" />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{name}</p>
              <p className="truncate text-xs text-muted-foreground">{user?.email}</p>
              {user?.role?.name && (
                <span className="mt-1 inline-block rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary">
                  {user.role.name}
                </span>
              )}
              {user?.is_platform_admin && (
                <span className="mt-1 inline-block rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary">
                  Application owner
                </span>
              )}
            </div>
          </div>
          {schools.length > 1 && (
            <div className="border-t px-2.5 py-2">
              <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Switch school</p>
              {schools.map((school) => (
                <button
                  key={school.id}
                  type="button"
                  aria-current={school.id === activeSchoolId ? 'true' : undefined}
                  onClick={() => {
                    setOpen(false);
                    if (school.id !== activeSchoolId) onSelectSchool?.(school.id);
                  }}
                  className={cn(
                    'block w-full truncate rounded-lg px-2.5 py-2 text-left text-sm transition-colors hover:bg-accent',
                    school.id === activeSchoolId && 'font-semibold text-primary',
                  )}
                >
                  {school.name}
                </button>
              ))}
            </div>
          )}
          <div className="border-t pt-1.5">
            <button
              type="button"
              onClick={onLogout}
              className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium text-destructive transition-colors hover:bg-destructive/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <LogOut className="h-4 w-4" />
              Log out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
