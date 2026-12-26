import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Check, Mail, MoreHorizontal, Wallet } from 'lucide-react';
import { resendEmailVerification } from '../api/client';
import { useNotification } from '../hooks';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';

const FEATURES = [
  'Record income and expenses and reconcile them with bank statements',
  'Track student fees, payroll and staff loans in one place',
  'Tax estimates and a full audit log for every change',
];

const STEPS = [
  { label: 'Account created', state: 'done' },
  { label: 'Verify your email (check your inbox)', state: 'current' },
  { label: 'Wait for approval, then sign in', state: 'next' },
] as const;

function StepMarker({ state, number }: { state: 'done' | 'current' | 'next'; number: number }) {
  const base = 'flex h-8 w-8 shrink-0 items-center justify-center rounded-full';
  if (state === 'done') return <span className={`${base} bg-primary text-primary-foreground`}><Check className="h-4 w-4" aria-hidden="true" /></span>;
  if (state === 'current') return <span className={`${base} border-2 border-brand-accent text-brand-accent`}><MoreHorizontal className="h-4 w-4" aria-hidden="true" /></span>;
  return <span className={`${base} border-2 border-border text-xs font-semibold text-muted-foreground`} aria-hidden="true">{number}</span>;
}

/** The dark brand panel beside the page on wide screens. */
function BrandPanel() {
  return (
    <aside className="hidden lg:flex flex-col justify-between gap-10 bg-[hsl(200_28%_11%)] p-12 text-white">
      <div className="flex items-center gap-3">
        <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-[hsl(174_55%_45%)] text-[hsl(200_28%_11%)]">
          <Wallet className="h-6 w-6" aria-hidden="true" />
        </span>
        <span className="text-2xl font-bold">FinanceAudit</span>
      </div>
      <div className="space-y-6">
        <p className="text-sm font-bold uppercase tracking-widest text-[hsl(174_55%_55%)]">For schools</p>
        <p className="font-display text-4xl font-bold leading-tight">Clean books.<br />Clear fees.<br />No surprises.</p>
        <ul className="space-y-4">
          {FEATURES.map((feature) => (
            <li key={feature} className="flex gap-4 text-white/80">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-white/10 text-[hsl(174_55%_55%)]">
                <Check className="h-4 w-4" aria-hidden="true" />
              </span>
              {feature}
            </li>
          ))}
        </ul>
      </div>
      <p className="rounded-2xl border border-white/10 bg-white/5 p-6 text-sm text-white/80">
        Each school has its own records and its own users.
      </p>
    </aside>
  );
}

/** Where registering, and signing in before confirming the email address, both land. */
export function CheckEmail() {
  const notify = useNotification();
  const known = (useLocation().state as { email?: string } | null)?.email ?? '';
  const [email, setEmail] = useState(known);
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState('');

  const resend = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setMessage('');
    try {
      setMessage((await resendEmailVerification(email)).message);
    } catch {
      notify.error('Could not send the activation email. Please try again later.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="grid min-h-[100dvh] bg-background lg:grid-cols-[minmax(20rem,30%)_1fr]">
      <BrandPanel />
      <div className="flex min-w-0 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-5 text-sm text-muted-foreground sm:px-10">
          <Link to="/" className="flex items-center gap-2 hover:text-foreground">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />Back to home
          </Link>
          <p>Already have an account? <Link to="/login" className="font-semibold text-foreground hover:underline">Sign in</Link></p>
        </header>
        <main className="mx-auto w-full max-w-2xl space-y-8 px-6 py-12">
          <span className="flex h-24 w-24 items-center justify-center rounded-3xl bg-primary/10 text-primary">
            <Mail className="h-10 w-10" aria-hidden="true" />
          </span>
          <div className="space-y-3">
            <h1 className="text-3xl font-bold sm:text-4xl">Next step: verify your email</h1>
            <p className="text-lg text-muted-foreground">
              We've sent a confirmation link to {known ? <span className="break-words text-foreground">{known}</span> : 'your email'}.
              Click it to activate your account. It expires after 24 hours, and an administrator then approves your access.
            </p>
          </div>

          <section aria-labelledby="next-steps" className="rounded-2xl border border-border bg-muted/40 p-6 sm:p-8">
            <h2 id="next-steps" className="text-sm font-bold uppercase tracking-widest text-muted-foreground">Your next steps</h2>
            <ol className="mt-5 space-y-4">
              {STEPS.map((step, index) => (
                <li key={step.label} className="flex items-center gap-4" aria-current={step.state === 'current' ? 'step' : undefined}>
                  <StepMarker state={step.state} number={index + 1} />
                  <span className={step.state === 'done' ? 'text-muted-foreground line-through' : 'font-medium'}>{step.label}</span>
                </li>
              ))}
            </ol>
          </section>

          <p className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
            <strong>Can't find the email?</strong> Check your <strong>spam or junk folder</strong> and mark it as "Not spam"
            so future emails reach your inbox.
          </p>

          <form onSubmit={resend} className="space-y-4">
            {!known && (
              <div className="space-y-2">
                <Label htmlFor="activation-email">Email</Label>
                <Input id="activation-email" type="email" autoComplete="email" value={email} required
                  onChange={(e) => setEmail(e.target.value)} />
              </div>
            )}
            <div className="flex flex-wrap gap-4">
              <Button asChild size="lg">
                <Link to="/login">Go to sign in<ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" /></Link>
              </Button>
              <Button type="submit" size="lg" variant="outline" disabled={sending || !email}>
                {sending ? 'Sending link...' : 'Resend email'}
              </Button>
            </div>
            {message && <p role="status" className="text-sm text-muted-foreground">{message}</p>}
          </form>
        </main>
      </div>
    </div>
  );
}
