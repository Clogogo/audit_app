import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, MailCheck } from 'lucide-react';
import { verifyEmail } from '../api/client';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { AuthLayout } from '../components/AuthLayout';

export function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const [busy, setBusy] = useState(false);
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const confirm = async () => {
    setBusy(true);
    setError('');
    try {
      const result = await verifyEmail(token, password);
      setMessage(result.message);
    } catch (err: any) {
      setError(String(err.response?.data?.detail ?? 'The verification link could not be used. Request a new one from the sign-in page.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title="Confirm your email" description="Confirm that you control this email address to continue.">
      {message ? (
        <div role="status" className="space-y-5 text-center">
          <CheckCircle2 className="mx-auto h-10 w-10 text-primary" />
          <p className="text-sm text-muted-foreground">{message}</p>
          <Button asChild className="w-full"><Link to="/login">Go to sign in</Link></Button>
        </div>
      ) : (
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void confirm(); }}>
          <MailCheck className="mx-auto h-10 w-10 text-primary" />
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div className="space-y-2">
            <Label htmlFor="verify-password">Password</Label>
            <Input id="verify-password" type="password" autoComplete="current-password" value={password}
              onChange={(e) => setPassword(e.target.value)} />
            <p className="text-xs text-muted-foreground">
              Enter the password you chose when you registered. If that was not you,{' '}
              <Link to="/forgot-password" className="text-primary hover:underline">reset it</Link> first.
            </p>
          </div>
          <Button type="submit" className="w-full" disabled={!token || !password || busy}>
            {busy ? 'Confirming...' : 'Confirm email address'}
          </Button>
          <p className="text-center text-sm text-muted-foreground">
            <Link to="/login" className="text-primary hover:underline">Return to sign in</Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
