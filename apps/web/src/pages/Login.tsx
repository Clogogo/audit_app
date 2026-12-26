import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { LogIn } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useNotification } from '../hooks';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { AuthLayout } from '../components/AuthLayout';
import { resendEmailVerification } from '../api/client';

export function Login() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const notify = useNotification();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const [showResend, setShowResend] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setShowResend(false);

    try {
      await login(email, password);
      notify.success('Welcome back');
      navigate('/');
    } catch (err: any) {
      // Handle different error types
      if (err.response?.status === 401) {
        notify.error('Incorrect email or password');
      } else if (err.response?.status === 403) {
        const detail = String(err.response?.data?.detail ?? '');
        setShowResend(detail.toLowerCase().includes('verify your email'));
        notify.error(detail.toLowerCase().includes('verify your email')
          || detail.toLowerCase().includes('administrator')
          || detail.toLowerCase().includes('application-owner')
          ? detail
          : 'This account does not have access to an active school.');
      } else if (err.response?.data?.detail) {
        const detail = err.response.data.detail;

        // Handle validation errors
        if (Array.isArray(detail)) {
          const emailError = detail.find((e: any) => e.loc?.includes('email'));
          if (emailError) {
            notify.error('Enter a valid email address');
          } else {
            notify.error(detail[0].msg || 'Invalid input');
          }
        } else {
          notify.error(String(detail));
        }
      } else {
        notify.error('Couldn’t sign in. Check your connection and try again.');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setResending(true);
    try {
      const result = await resendEmailVerification(email);
      notify.success(result.message);
    } catch {
      notify.error('Could not send the verification email. Please try again later.');
    } finally {
      setResending(false);
    }
  };

  return (
    <AuthLayout
      title="Welcome Back"
      description="Sign in to your account to continue"
      footer={
        <>
          Don't have an account?{' '}
          <Link to="/register" className="text-primary hover:underline font-medium">
            Register here
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            placeholder="your@email.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            disabled={loading}
          />
        </div>
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <Label htmlFor="password">Password</Label>
            <Link to="/forgot-password" className="text-xs text-primary hover:underline">
              Forgot password?
            </Link>
          </div>
          <Input
            id="password"
            type="password"
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            disabled={loading}
          />
        </div>
        <Button type="submit" className="w-full" disabled={loading}>
          {loading ? (
            <>Signing in...</>
          ) : (
            <>
              <LogIn className="h-4 w-4 mr-2" />
              Sign In
            </>
          )}
        </Button>
      </form>
      {showResend && (
        <Button type="button" variant="outline" className="mt-3 w-full" onClick={handleResend} disabled={resending || !email}>
          {resending ? 'Sending link...' : 'Resend verification email'}
        </Button>
      )}
    </AuthLayout>
  );
}
