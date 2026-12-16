import { BrainCircuit } from 'lucide-react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/useAuth';

export function AuthLoadingScreen() {
  return (
    <div className="auth-loading-screen" role="status" aria-live="polite">
      <div className="auth-loading-card">
        <div className="brand-icon auth-loading-icon">
          <BrainCircuit size={24} />
        </div>
        <h2>Knowly AI</h2>
        <p>Verifying your workspace session...</p>
        <div className="auth-loading-bar">
          <span />
        </div>
      </div>
    </div>
  );
}

export default function ProtectedRoute() {
  const { isAuthenticated, isCheckingAuth } = useAuth();
  const location = useLocation();

  if (isCheckingAuth) {
    return <AuthLoadingScreen />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return <Outlet />;
}
