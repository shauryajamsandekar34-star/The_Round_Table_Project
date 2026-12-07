import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function ProtectedRoute({ children }) {
  const { user, loading, isFirebaseConfigured } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="page-center">
        <div className="spinner" />
        <p className="muted">Checking your session...</p>
      </div>
    );
  }

  if (!isFirebaseConfigured) {
    return (
      <div className="page-center">
        <div className="card auth-card">
          <h2>Firebase Configuration Required</h2>
          <p className="muted">
            Copy <code>frontend/.env.example</code> to <code>frontend/.env</code> and add your Firebase Web configuration to enable authentication.
          </p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return children;
}
