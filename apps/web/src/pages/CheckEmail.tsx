import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { MailWarning } from 'lucide-react';
import { resendEmailVerification } from '../api/client';
import { useNotification } from '../hooks';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { AuthLayout } from '../components/AuthLayout';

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
    <AuthLayout title="Activate your account" description="Your account is not activated yet.">
      <form onSubmit={resend} className="space-y-4">
        <MailWarning className="mx-auto h-10 w-10 text-primary" aria-hidden="true" />
        <p className="text-center text-sm text-muted-foreground">
          Open the activation link we emailed{known ? ' to ' : ' you'}
          {known && <strong className="break-words text-foreground">{known}</strong>}. It expires after 24 hours.
          After that, an administrator still has to approve your access before you can sign in.
        </p>
        {!known && (
          <div className="space-y-2">
            <Label htmlFor="activation-email">Email</Label>
            <Input id="activation-email" type="email" autoComplete="email" value={email} required
              onChange={(e) => setEmail(e.target.value)} />
          </div>
        )}
        {message && <p role="status" className="text-center text-sm text-muted-foreground">{message}</p>}
        <Button type="submit" variant="outline" className="w-full" disabled={sending || !email}>
          {sending ? 'Sending link...' : 'Resend activation email'}
        </Button>
        <p className="text-center text-sm text-muted-foreground">
          <Link to="/login" className="text-primary hover:underline">Return to sign in</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
