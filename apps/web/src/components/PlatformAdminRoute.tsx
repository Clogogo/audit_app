import { Navigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';

export function PlatformAdminRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  return user?.is_platform_admin ? <>{children}</> : <Navigate to="/" replace />;
}
